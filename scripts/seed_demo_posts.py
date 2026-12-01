"""Siembra un set de posts demo con contenido real y una miniatura propia.

Contexto: los posts actuales los generó el endpoint de Faker de ``apps/blog``
—títulos y cuerpos en inglés, sin miniatura y sin sentido ("Boinga boinga
boinga")— así que el blog no se puede mostrar como demo. Este script reemplaza
ese lote por 30 artículos escritos a mano, en español y repartidos en partes
iguales entre las 10 categorías existentes.

Cada post se crea con el mismo contrato que usa el flujo de alta de la API
(``apps/blog/views.py``): fila de ``Media`` para la miniatura con la clave
``media/blog/posts/<usuario>/<slug>/<archivo>``, y una fila de ``Heading`` por
cada subtítulo, para que la navegación interna del artículo siga funcionando.

Uso:
    docker compose exec -T blog_w_authentication_backend \
        python scripts/seed_demo_posts.py --reset

``--reset`` es obligatorio: borra todos los ``Post`` y lo que cuelga de ellos
(comentarios, likes, compartidos, vistas, interacciones, analíticas,
encabezados) y las filas de ``Media`` que son miniaturas de posts. Sin el flag
el script se niega a correr, porque apilar un lote nuevo sobre el viejo deja el
sitio con el doble de posts y sin forma de distinguirlos.

La media de perfil (``media/users/...``, ``media/profiles/...``) y las claves
estáticas nunca se tocan, y los objetos de las miniaturas viejas tampoco se
borran del bucket: se crean claves nuevas, así que un objeto huérfano solo
ocupa lugar.
"""

import argparse
import os
import sys
from datetime import timedelta
from pathlib import Path

import django

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
# El generador de placeholders vive al lado: se importa para reusar el dibujo
# en lugar de duplicarlo.
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from bs4 import BeautifulSoup  # noqa: E402
from django.core.cache import cache  # noqa: E402
from django.core.files.base import ContentFile  # noqa: E402
from django.db import transaction  # noqa: E402
from django.db.models import Q  # noqa: E402
from django.utils import timezone  # noqa: E402
from django.utils.text import slugify  # noqa: E402

from apps.authentication.models import UserAccount  # noqa: E402
from apps.blog.models import (  # noqa: E402
    Category,
    Comment,
    Heading,
    Post,
    PostAnalytics,
    PostInteraction,
    PostLike,
    PostShare,
    PostView,
)
from apps.blog.views import PostAuthorViews  # noqa: E402
from apps.media.models import Media  # noqa: E402
from apps.user_profile.models import UserProfile  # noqa: E402
from core.cache_utils import delete_pattern
from core.storage_backends import PublicMediaStorage  # noqa: E402
from generate_placeholder_media import FORMATS, render  # noqa: E402

# Las claves de `Media` incluyen el segmento `media/`, que es el `location` del
# storage público. Se arma igual que en el resto de la app y se descuenta antes
# de tocar el storage, que lo vuelve a agregar.
KEY_PREFIX = "media/"
THUMBNAIL_DIRECTORY = "blog/posts"
THUMBNAIL_EXTENSION = "jpg"
THUMBNAIL_MIME = FORMATS[THUMBNAIL_EXTENSION][1]

# Prefijos de media que no son de posts y por lo tanto no se tocan nunca.
PROFILE_PREFIXES = ("users/", "profiles/", "qrcode/")

# Roles que acepta el endpoint de autoría (`PostAuthorViews`): `customer` queda
# afuera, así que solo se reparte entre editores y administradores.
AUTHOR_ROLES = ("editor", "admin")

# Cuántos posts del lote quedan destacados (el home muestra una sección aparte).
FEATURED_INDEXES = (0, 7, 15, 23)

# Ventana aproximada de publicación: 10 meses hacia atrás desde hoy.
SPREAD_DAYS = 300


# Contenido curado: 3 artículos por categoría, agrupados por el slug de la
# categoría tal como existe en la base. Los títulos, descripciones, cuerpos y
# palabras clave son propios del blog: no se generan al vuelo.
CURATED_POSTS = {
    "programacion": [
        {
            "title": "Medir antes de optimizar: el perfilador como primera herramienta",
            "description": (
                "Antes de reescribir una función conviene saber cuánto pesa en el "
                "tiempo total. Guía práctica para perfilar con datos y no con intuición."
            ),
            "keywords": "optimizacion, profiling, cProfile, rendimiento, python",
            "content": (
                "<p>La intuición sobre el rendimiento suele fallar. Cuando un proceso "
                "tarda más de lo esperado, la primera hipótesis apunta casi siempre al "
                "bucle más feo o a la consulta que se ve complicada, y muchas veces el "
                "tiempo real se consume en una serialización inocente o en una llamada "
                "de red que nadie estaba mirando.</p>"
                "<h2>Empezar por el perfil, no por el código</h2>"
                "<p>Un perfilador responde una pregunta concreta: dónde se va el tiempo. "
                "En Python, <strong>cProfile</strong> alcanza para tener una foto inicial; "
                "ordenar la salida por tiempo acumulado muestra las funciones que dominan "
                "la ejecución y también cuántas veces se llaman. Ver una función de dos "
                "líneas llamada 400.000 veces cambia por completo la conversación.</p>"
                "<h2>Del perfil al experimento</h2>"
                "<p>Con el número en la mano, la optimización deja de ser una apuesta: se "
                "cambia una cosa, se vuelve a medir y se compara. Si la mejora no aparece "
                "en el perfil, se revierte. Ese ciclo corto evita el clásico refactor de "
                "tres días que termina con el mismo tiempo de respuesta y más código para "
                "mantener.</p>"
                "<p>La regla que mejor funciona en equipos chicos es simple: ninguna "
                "optimización entra sin un antes y un después medidos en el mismo entorno, "
                "con el mismo conjunto de datos y, si es posible, con una prueba que "
                "comprometa ambos resultados.</p>"
            ),
        },
        {
            "title": "Errores de diseño que se notan recién al sexto mes",
            "description": (
                "Dependencias circulares, módulos que todo lo importan y pruebas lentas: "
                "tres síntomas de un diseño que no escala y cómo destrabarlos sin reescribir."
            ),
            "keywords": "arquitectura, acoplamiento, dependencias, refactorizacion",
            "content": (
                "<p>Un proyecto recién empezado tolera casi cualquier estructura. El "
                "problema aparece cuando el equipo crece, cuando dos personas tocan el "
                "mismo módulo y cuando el primer refactor obliga a revisar cuarenta "
                "archivos para cambiar un nombre.</p>"
                "<h2>El módulo que todos importan</h2>"
                "<p>Cuando una utilidad pasa a depender de modelos, de configuración y de "
                "servicios a la vez, se convierte en un punto de paso obligatorio: "
                "cualquier cambio ahí arrastra al resto. La señal es concreta: abrir el "
                "archivo y encontrar diez imports de capas distintas. La salida no es "
                "dividirlo en cinco archivos iguales, sino devolver cada función al dominio "
                "al que pertenece.</p>"
                "<h2>Pruebas lentas como síntoma</h2>"
                "<p>Una suite que tarda veinte minutos no es un problema de infraestructura, "
                "es un problema de diseño: indica que las piezas no se pueden probar "
                "aisladas. Separar el cálculo puro de la entrada y la salida devuelve "
                "velocidad a las pruebas y, de paso, deja el código más fácil de leer.</p>"
                "<h2>La deuda que no se paga sola</h2>"
                "<p>Ninguno de estos síntomas se arregla con una semana de reescritura. Se "
                "arreglan con una regla sostenida: cada vez que se toca un módulo, se le "
                "quita una dependencia innecesaria. Después de tres meses de eso, el "
                "diagrama de dependencias se ordena solo.</p>"
            ),
        },
        {
            "title": "Mutable o inmutable: cómo decidir sin dogmatismo",
            "description": (
                "Las estructuras inmutables simplifican las pruebas y el estado compartido, "
                "pero no son gratis. Criterios prácticos para elegir caso por caso."
            ),
            "keywords": "inmutabilidad, estados, pruebas, diseño de codigo",
            "content": (
                "<p>Hay una discusión recurrente en casi todos los equipos: si un objeto "
                "debe poder cambiar después de creado. La respuesta corta es que depende "
                "del costo de copiar y de cuántas manos tocan ese dato, pero vale la pena "
                "desarmar la decisión en partes más chicas.</p>"
                "<h2>Qué se gana con la inmutabilidad</h2>"
                "<p>Un valor que no cambia se puede compartir sin coordinación, se puede "
                "cachear y se puede comparar por contenido. Si dos partes del sistema "
                "tienen una referencia al mismo objeto, ninguna puede sorprender a la otra. "
                "También desaparecen las pruebas que existen solo para verificar que una "
                "función no mutó su argumento.</p>"
                "<h2>Qué se paga</h2>"
                "<p>Copiar estructuras grandes cuesta memoria y tiempo. En lenguajes sin "
                "soporte nativo, la inmutabilidad total termina en cadenas de copias "
                "difíciles de leer. El punto medio habitual es dejar inmutable lo que viaja "
                "entre capas y mutable lo que vive dentro de un algoritmo corto y "
                "acotado.</p>"
                "<h2>Una regla de bolsillo</h2>"
                "<p>Si el dato cruza un límite de proceso, de hilo o de módulo, conviene "
                "inmutable. Si nace, se transforma y muere dentro de una función de veinte "
                "líneas, mutable está bien. Esa regla resuelve la mayoría de los casos sin "
                "discusiones de escuela.</p>"
            ),
        },
    ],
    "desarrollo-web": [
        {
            "title": "Checklist de publicación: qué revisar antes del deploy",
            "description": (
                "Una lista corta y concreta que evita los incidentes más comunes del primer "
                "día en producción: cabeceras, redirecciones, caché y monitoreo."
            ),
            "keywords": "deploy, produccion, checklist, cache, monitoreo",
            "content": (
                "<p>Publicar no es subir archivos. La mayoría de los incidentes del primer "
                "día se repiten: una redirección mal armada, un recurso servido por HTTP, "
                "una caché que conserva el HTML viejo o un certificado que vence el fin de "
                "semana.</p>"
                "<h2>Cabeceras y contenido mixto</h2>"
                "<p>Antes de anunciar el lanzamiento conviene recorrer el sitio con las "
                "herramientas del navegador abiertas y confirmar que no haya recursos "
                "bloqueados por contenido mixto, que las fuentes se sirvan desde el mismo "
                "origen y que las imágenes declaren sus dimensiones. Un solo recurso que "
                "falla degrada la percepción de todo el sitio.</p>"
                "<h2>Redirecciones y caché</h2>"
                "<p>Cada URL vieja necesita un destino claro y las reglas tienen que ser "
                "explícitas. Después hay que revisar la política de caché de los documentos "
                "HTML: si el CDN guarda una página con datos de sesión, el problema aparece "
                "recién cuando dos usuarios distintos empiezan a quejarse.</p>"
                "<h2>Monitoreo el primer día</h2>"
                "<p>Un panel con cinco métricas alcanza: tasa de error del servidor, "
                "latencia del percentil 95, disponibilidad de la base, errores del cliente "
                "y estado de los trabajos en segundo plano. Lo importante es mirarlas "
                "durante las primeras horas, no descubrirlas cuando ya falló algo.</p>"
            ),
        },
        {
            "title": "Renderizado híbrido en Next.js: cuándo conviene cada modo",
            "description": (
                "Servidor, cliente, estático e incremental no son excluyentes. Cómo elegir "
                "el modo de renderizado por página según el dato y su frecuencia de cambio."
            ),
            "keywords": "nextjs, renderizado, ssr, ssg, isr",
            "content": (
                "<p>Next.js ofrece varias formas de producir HTML y la decisión no es "
                "ideológica: depende de dónde vive el dato y cada cuánto cambia. Elegir mal "
                "se nota en la factura y en la latencia que percibe el usuario.</p>"
                "<h2>Estático con revalidación</h2>"
                "<p>Una página que lee datos públicos y tolera estar unos minutos "
                "desactualizada se genera una vez y se revalida por intervalos. Es el modo "
                "más barato y el más rápido: el usuario recibe HTML desde el borde sin "
                "esperar a la base.</p>"
                "<h2>Servidor por petición</h2>"
                "<p>Cuando el contenido depende de la sesión o de un parámetro que no se "
                "puede precalcular, el renderizado en el servidor evita el parpadeo y entrega "
                "el HTML completo a los buscadores. El costo es una invocación por visita, "
                "así que conviene reservarlo para las páginas que realmente lo "
                "necesitan.</p>"
                "<h2>Cliente, el último recurso</h2>"
                "<p>Renderizar en el cliente tiene sentido en componentes interactivos: un "
                "selector, un carrito, un editor. Usarlo para el contenido principal obliga "
                "a mostrar estados de carga y empeora la carga percibida. La regla práctica "
                "es que el HTML inicial ya contenga lo que el usuario vino a buscar.</p>"
            ),
        },
        {
            "title": "Accesibilidad: cinco arreglos con mejor relación costo-beneficio",
            "description": (
                "Sin rediseñar nada, cinco cambios resuelven buena parte de los problemas "
                "de accesibilidad de un sitio: etiquetas, foco, contraste, alternativo y orden."
            ),
            "keywords": "accesibilidad, a11y, contraste, teclado, html",
            "content": (
                "<p>La accesibilidad suele plantearse como un proyecto enorme. En la "
                "práctica, cinco correcciones resuelven la mayor parte de los problemas que "
                "encuentra una auditoría básica, y ninguna requiere rediseñar "
                "pantallas.</p>"
                "<h2>Etiquetas y foco</h2>"
                "<p>Todo campo de formulario necesita una etiqueta asociada, no solo un "
                "texto de ejemplo adentro. Y todo elemento interactivo necesita un indicador "
                "de foco visible: si se quita el contorno del navegador sin reemplazarlo, la "
                "navegación con teclado se vuelve imposible.</p>"
                "<h2>Contraste y texto alternativo</h2>"
                "<p>El texto del cuerpo debería llegar a una relación de contraste de 4.5 a "
                "1. Un gris claro sobre blanco se ve elegante en la maqueta y desaparece al "
                "sol en un teléfono. Para las imágenes, el texto alternativo describe la "
                "función de la imagen; si es decorativa, se deja vacío.</p>"
                "<h2>Orden del documento</h2>"
                "<p>Los encabezados tienen que respetar la jerarquía y el orden del código "
                "debe coincidir con el orden visual. Un lector de pantalla no adivina: "
                "recorre el documento. Revisar el sitio con la tecla de tabulación y con el "
                "esquema de encabezados alcanza para detectar la mayoría de los "
                "desórdenes.</p>"
            ),
        },
    ],
    "backend": [
        {
            "title": "Paginación de APIs: por qué el offset se rompe al crecer",
            "description": (
                "La paginación por desplazamiento repite filas y salta registros cuando la "
                "tabla cambia. Cómo pasar a cursores sin romper a los clientes existentes."
            ),
            "keywords": "paginacion, api, sql, cursores, offset",
            "content": (
                "<p>La paginación por <strong>offset</strong> es la primera que se implementa "
                "y la que antes muestra sus límites. Con pocos datos funciona bien; cuando "
                "la tabla crece y el ordenamiento no es único, las páginas empiezan a "
                "repetir o perder filas.</p>"
                "<h2>El problema del desplazamiento</h2>"
                "<p>Cuando el cliente pide la página tres con un desplazamiento de sesenta "
                "registros, la base tiene que leer y descartar esos sesenta antes de "
                "devolver los siguientes. Además, si entre una página y otra se inserta un "
                "registro, todo lo que sigue se corre un lugar.</p>"
                "<h2>Cursores: recordar el último registro</h2>"
                "<p>La paginación por cursor devuelve un identificador opaco que representa "
                "el último elemento entregado. La siguiente consulta pide los registros "
                "posteriores a ese punto, con un índice que aprovecha el ordenamiento. El "
                "resultado es estable y el costo no crece con el número de página.</p>"
                "<h2>Convivir con clientes viejos</h2>"
                "<p>Migrar no exige cortar el contrato de golpe: se puede exponer el cursor "
                "junto al desplazamiento, documentar el parámetro nuevo y depreciar el "
                "anterior con fecha. Lo importante es que el cliente nuevo no dependa del "
                "número de página, porque ese número deja de ser confiable.</p>"
            ),
        },
        {
            "title": "Idempotencia en escrituras: claves, reintentos y duplicados",
            "description": (
                "Un reintento de red no debería crear dos pedidos. Cómo implementar claves "
                "de idempotencia en un endpoint de escritura y qué responder cuando se repite."
            ),
            "keywords": "idempotencia, api, reintentos, concurrencia, rest",
            "content": (
                "<p>Los clientes reintentan. Un timeout no distingue entre una petición que "
                "no llegó y una que se procesó pero cuya respuesta se perdió. Sin "
                "protección, el reintento crea un segundo pedido, un segundo cobro o un "
                "segundo correo.</p>"
                "<h2>La clave de idempotencia</h2>"
                "<p>El cliente genera un identificador único por operación lógica y lo "
                "envía en una cabecera. El servidor guarda esa clave junto al resultado de "
                "la operación. Si la misma clave vuelve a aparecer, devuelve el resultado "
                "original en lugar de ejecutar otra vez.</p>"
                "<h2>Qué estado guardar</h2>"
                "<p>La clave necesita un alcance claro, normalmente el usuario que la emite, "
                "y una ventana de retención. Guardar el cuerpo de la respuesta permite "
                "contestar igual que la primera vez, lo que evita que el cliente vea un "
                "éxito y luego un error confuso.</p>"
                "<h2>Concurrencia y límites</h2>"
                "<p>Dos reintentos simultáneos con la misma clave se resuelven con una "
                "restricción única en la base, no con una consulta previa: entre la consulta "
                "y la escritura siempre hay una ventana. La restricción resuelve la carrera "
                "y deja el código más simple.</p>"
            ),
        },
        {
            "title": "Colas de tareas: cuándo ayudan y cuándo agregan latencia",
            "description": (
                "Mover trabajo a una cola no siempre mejora un flujo. Criterios para decidir "
                "qué va en segundo plano, cómo medir el atraso y qué hacer si la cola se llena."
            ),
            "keywords": "colas, celery, segundo plano, latencia, trabajadores",
            "content": (
                "<p>La recomendación habitual es mover a segundo plano todo lo que sea "
                "lento. Aplicada sin criterio, esa regla convierte operaciones simples en "
                "flujos de dos pasos con estados intermedios que nadie pidió.</p>"
                "<h2>Qué gana con una cola</h2>"
                "<p>Una tarea encola bien cuando no necesita respuesta inmediata, cuando "
                "puede reintentarse sin efectos dobles y cuando conviene absorber picos. "
                "Enviar correos, generar miniaturas o sincronizar con un tercero entran en "
                "esa categoría.</p>"
                "<h2>Qué pierde</h2>"
                "<p>La cola agrega latencia y una fuente de fallos más: si el trabajador "
                "está caído, el usuario ve un éxito que nunca se completa. Para un envío que "
                "debe confirmarse en la misma respuesta, ejecutarlo en línea es más "
                "honesto.</p>"
                "<h2>Medir el atraso</h2>"
                "<p>La métrica que importa no es cuántas tareas hay en la cola, sino cuánto "
                "tiempo lleva esperando la más vieja. Con esa serie se decide si escalar "
                "trabajadores. Y siempre conviene una política de descarte: una tarea vieja "
                "que perdió sentido suele ser peor que una tarea faltante.</p>"
            ),
        },
    ],
    "frontend": [
        {
            "title": "Estado en React: cuándo alcanza con estado local",
            "description": (
                "Antes de sumar una librería de estado global conviene revisar si el dato es "
                "realmente del servidor. Un repaso de las decisiones que evitan sobreingeniería."
            ),
            "keywords": "react, estado, hooks, redux, frontend",
            "content": (
                "<p>Casi todos los proyectos de React terminan con más estado global del "
                "necesario. La causa suele ser la misma: se trata como estado de aplicación "
                "algo que en realidad es estado de servidor, que solo necesita ser leído y "
                "cacheado.</p>"
                "<h2>Estado local primero</h2>"
                "<p>Un formulario, un desplegable, una pestaña activa: todo eso vive bien en "
                "el componente. Moverlo a un store global agrega indirección y acopla "
                "componentes que no tienen por qué conocerse.</p>"
                "<h2>Estado del servidor</h2>"
                "<p>Los datos que vienen de una API tienen problemas propios: cuándo "
                "revalidar, cómo evitar parpadeos, qué hacer con los errores. Eso lo resuelve "
                "una capa de consulta dedicada, no un estado global escrito a mano.</p>"
                "<h2>Cuándo una librería se justifica</h2>"
                "<p>Hay un caso legítimo: un dato compartido por partes lejanas del árbol "
                "que cambia con frecuencia y que no proviene del servidor. Si no se puede "
                "describir ese caso en una frase concreta, probablemente todavía no haga "
                "falta ninguna librería.</p>"
            ),
        },
        {
            "title": "Rendimiento percibido: medir lo que el usuario siente",
            "description": (
                "Bajar el tamaño del bundle no siempre mejora la experiencia. Las métricas de "
                "carga percibida que conviene seguir y cómo evitar que un spinner las arruine."
            ),
            "keywords": "rendimiento, web vitals, lcp, cls, ux",
            "content": (
                "<p>Un sitio puede tener un bundle chico y sentirse lento. La diferencia "
                "está en cuándo aparece el contenido útil y en cuánto se mueve la página "
                "mientras carga.</p>"
                "<h2>Las tres métricas que importan</h2>"
                "<p>La carga del elemento principal mide cuándo se ve el contenido central. "
                "La interactividad mide cuándo el usuario puede tocar algo y obtener "
                "respuesta. La estabilidad visual mide cuánto salta el diseño mientras "
                "tanto. Las tres se miden en visitas reales, no solo en el laboratorio.</p>"
                "<h2>Placeholders que ayudan y placeholders que estorban</h2>"
                "<p>Un esqueleto con las dimensiones exactas del contenido final mejora la "
                "percepción. Un spinner centrado que después se reemplaza por una lista de "
                "otra altura empeora: la página se mueve justo cuando el usuario iba a "
                "tocar.</p>"
                "<h2>Priorizar imágenes y fuentes</h2>"
                "<p>La imagen principal de cada página merece prioridad alta; el resto se "
                "carga diferido. Las fuentes conviene precargarlas y limitar variantes. Son "
                "dos cambios chicos con efecto visible en la primera visita, que es la única "
                "que el usuario recuerda.</p>"
            ),
        },
        {
            "title": "Formularios complejos sin librerías mágicas",
            "description": (
                "Validación, estado derivado y errores accesibles: una estructura simple que "
                "escala desde un campo hasta un formulario de veinte, sin dependencias extra."
            ),
            "keywords": "formularios, react, validacion, accesibilidad, estado",
            "content": (
                "<p>Un formulario de dos campos no necesita nada. Uno de veinte, con "
                "validaciones cruzadas y pasos, necesita una estructura; no necesariamente "
                "una librería.</p>"
                "<h2>Un solo origen de verdad</h2>"
                "<p>El formulario guarda los valores tal como los escribe el usuario. Todo lo "
                "demás se deriva: si es válido, si hay cambios sin guardar, si se puede "
                "enviar. Duplicar esos estados en variables independientes es la fuente más "
                "común de errores de sincronización.</p>"
                "<h2>Validar al salir del campo</h2>"
                "<p>Validar en cada tecla castiga al usuario mientras escribe. Validar solo "
                "al enviar lo deja descubrir todo junto. El punto medio es validar cuando el "
                "campo pierde el foco y, una vez que mostró un error, revalidar mientras se "
                "escribe.</p>"
                "<h2>Errores que se anuncian</h2>"
                "<p>El mensaje de error tiene que estar asociado al campo y anunciarse a "
                "quien usa lector de pantalla. Además, al enviar con errores conviene mover "
                "el foco al primer campo inválido: es la diferencia entre un formulario "
                "usable y uno que parece no responder.</p>"
            ),
        },
    ],
    "frameworks": [
        {
            "title": "Django frente a FastAPI: la comparación que importa",
            "description": (
                "Más allá de la sintaxis, la elección cambia el trabajo diario: ORM y "
                "migraciones, administración, tareas y el costo real de la asincronía."
            ),
            "keywords": "django, fastapi, python, orm, migraciones",
            "content": (
                "<p>Django y FastAPI resuelven el mismo problema con filosofías distintas. "
                "Comparar la velocidad de un endpoint aislado dice poco; lo que define el "
                "día a día es lo que cada framework trae resuelto.</p>"
                "<h2>ORM y migraciones</h2>"
                "<p>El ORM de Django incluye un sistema de migraciones con historial y "
                "reversión, y un generador que compara modelos con el esquema. FastAPI no "
                "impone ORM, lo que da libertad y traslada esa responsabilidad al "
                "equipo.</p>"
                "<h2>Administración y tareas</h2>"
                "<p>Tener un panel de administración listo el primer día cambia el ritmo de "
                "un proyecto con contenido. Y un ecosistema maduro de tareas en segundo plano "
                "evita integrar piezas a mano.</p>"
                "<h2>El costo real de la asincronía</h2>"
                "<p>La ventaja asíncrona se paga en bibliotecas: si la mitad de la cadena de "
                "dependencias es sincrónica, el beneficio se diluye. La pregunta correcta no "
                "es cuál es más rápido, sino qué proporción del trabajo es espera de entrada "
                "y salida.</p>"
            ),
        },
        {
            "title": "El ciclo de vida de una migración en Django",
            "description": (
                "Desde el primer makemigrations hasta el deploy en caliente: cómo escribir "
                "migraciones reversibles y por qué las de datos merecen un tratamiento aparte."
            ),
            "keywords": "django, migraciones, deploy, esquema, datos",
            "content": (
                "<p>Una migración no es solo un cambio de esquema: es un paso de despliegue "
                "que tiene que convivir con la versión anterior de la aplicación, al menos "
                "durante unos minutos.</p>"
                "<h2>Separar esquema de datos</h2>"
                "<p>Cuando una misma migración cambia la estructura y mueve datos, un fallo a "
                "mitad de camino deja un estado difícil de reproducir. Conviene dividir: "
                "primero el esquema, después el relleno, y cada paso con su "
                "verificación.</p>"
                "<h2>Escribir la reversión</h2>"
                "<p>La función inversa rara vez se prueba, y es justo la que se necesita a "
                "las dos de la mañana. Aun cuando la migración parezca trivial, escribir la "
                "vuelta obliga a pensar qué información se pierde y si eso es "
                "aceptable.</p>"
                "<h2>Operaciones que bloquean</h2>"
                "<p>Agregar una columna con valor por defecto puede reescribir la tabla "
                "entera según la versión de la base. En tablas grandes conviene agregar en "
                "pasos y hacer el relleno por lotes. Un despliegue tranquilo se parece más a "
                "una secuencia de cambios chicos que a una migración heroica.</p>"
            ),
        },
        {
            "title": "Estructurar un proyecto de Django para que crezca",
            "description": (
                "Apps por dominio, servicios explícitos y configuración por entorno: una "
                "organización que evita que la carpeta de vistas se vuelva el centro de todo."
            ),
            "keywords": "django, arquitectura, apps, servicios, configuracion",
            "content": (
                "<p>El esqueleto que genera Django sirve para empezar y estorba a los dos "
                "años. La diferencia entre un proyecto que escala y uno que se vuelve un "
                "archivo enorme está en dónde se pone la lógica.</p>"
                "<h2>Apps por dominio, no por tipo</h2>"
                "<p>Una app que contiene modelos, servicios y tareas de un mismo dominio se "
                "puede mover y entender sola. Una app llamada utilidades crece hasta que "
                "nadie se atreve a tocarla.</p>"
                "<h2>Vistas delgadas, servicios explícitos</h2>"
                "<p>La vista valida la entrada y devuelve la respuesta. La operación de "
                "negocio vive en una función que recibe datos planos y no conoce el objeto de "
                "la petición. Así se puede llamar desde una tarea, desde un comando o desde "
                "una prueba, sin construir una petición falsa.</p>"
                "<h2>Configuración por entorno</h2>"
                "<p>Un archivo de configuración único con condicionales termina siendo "
                "ilegible. Separar base, desarrollo y producción, con variables de entorno "
                "para los valores sensibles, evita además el clásico secreto commiteado por "
                "accidente.</p>"
            ),
        },
    ],
    "ciencias-de-datos": [
        {
            "title": "Limpieza de datos: los sesgos que aparecen antes del modelo",
            "description": (
                "Valores faltantes, duplicados y registros extremos condicionan todo el "
                "análisis posterior. Un método de revisión previa que deja decisiones registradas."
            ),
            "keywords": "limpieza de datos, calidad, sesgo, analisis, pandas",
            "content": (
                "<p>La mayor parte del trabajo analítico ocurre antes de ajustar cualquier "
                "modelo. Las decisiones que se toman en esa etapa, casi siempre sin "
                "documentar, determinan los resultados tanto como el algoritmo.</p>"
                "<h2>Faltantes que significan algo</h2>"
                "<p>Un valor ausente puede registrarse de tres formas: vacío, cero o un "
                "texto convenido. Cada una cuenta una historia distinta. Antes de imputar "
                "conviene preguntar si la ausencia es un dato en sí misma; muchas veces lo "
                "es y la imputación borra la señal que se buscaba.</p>"
                "<h2>Duplicados y unidad de análisis</h2>"
                "<p>Antes de contar hay que saber qué es una fila. Un cliente con cuatro "
                "filas de compras no es un cliente. Definir la unidad de análisis evita el "
                "error más caro del área: responder una pregunta distinta de la que se "
                "hizo.</p>"
                "<h2>Registrar las decisiones</h2>"
                "<p>Cada filtro aplicado debería quedar escrito junto al resultado: cuántas "
                "filas se descartaron y por qué. Ese registro permite reproducir el "
                "análisis, detectar sesgos y defender el número delante de quien lo va a "
                "usar.</p>"
            ),
        },
        {
            "title": "Funciones de ventana: el SQL que reemplaza tres JOIN",
            "description": (
                "Rankings, acumulados y comparaciones con la fila anterior se resuelven en "
                "una sola consulta. Ejemplos concretos y el costo de ordenar sin índice."
            ),
            "keywords": "sql, window functions, postgresql, analisis, ranking",
            "content": (
                "<p>Durante años la respuesta a un ranking por grupo era una consulta con "
                "subconsultas o un JOIN contra una vista agregada. Las funciones de ventana "
                "resuelven esos casos en una sola pasada.</p>"
                "<h2>Qué es una ventana</h2>"
                "<p>Una función de ventana calcula sobre un conjunto de filas relacionadas "
                "con la fila actual sin colapsarlas. Eso permite devolver, en la misma fila, "
                "el importe de la venta y el total del vendedor, sin agrupar.</p>"
                "<h2>Tres casos que aparecen siempre</h2>"
                "<p>El ranking por grupo con <strong>row_number</strong>, el acumulado mes a "
                "mes con una suma ordenada y la diferencia contra la fila anterior con "
                "<strong>lag</strong>. Con esas tres se cubre la mayoría de los informes que "
                "suelen resolverse con consultas anidadas difíciles de leer.</p>"
                "<h2>El costo de la ventana</h2>"
                "<p>Toda ventana ordenada requiere una ordenación, y eso cuesta memoria y "
                "tiempo. En tablas grandes conviene que el orden de la ventana coincida con "
                "un índice existente; si no coincide, la consulta funciona en desarrollo y "
                "se arrastra en producción.</p>"
            ),
        },
        {
            "title": "Documentar un dataset para que lo use otro equipo",
            "description": (
                "Un diccionario de datos, una versión identificable y el linaje de cada campo: "
                "lo mínimo para que un tablero no dependa de una sola persona."
            ),
            "keywords": "dataset, documentacion, linaje, versionado, diccionario de datos",
            "content": (
                "<p>Un dataset sin documentación es un activo que solo funciona mientras "
                "está disponible la persona que lo armó. La documentación mínima es más "
                "corta de lo que parece y tiene tres partes.</p>"
                "<h2>Diccionario de datos</h2>"
                "<p>Para cada campo: nombre, tipo, unidad, rango esperado y significado de "
                "los valores especiales. La pregunta que guía la redacción es simple: si este "
                "campo se llena mal, ¿cómo se nota? Ese detalle es el que evita análisis "
                "equivocados.</p>"
                "<h2>Versión y linaje</h2>"
                "<p>Cada tabla publicada necesita una versión que cambie cuando cambia el "
                "contenido, y un registro de qué la produjo: qué consultas, qué filtros y en "
                "qué fecha. Sin eso, dos tableros pueden mostrar números distintos y los dos "
                "tener razón.</p>"
                "<h2>Contrato con quien consume</h2>"
                "<p>Quien produce el dato se compromete a mantener nombres y formatos, y a "
                "avisar antes de cambiar. Quien lo consume se compromete a no inferir "
                "semántica de los códigos. Sin acuerdo escrito, el primer cambio de esquema "
                "se descubre con un tablero en blanco.</p>"
            ),
        },
    ],
    "machine-learning": [
        {
            "title": "Fugas de información: el error que infla el accuracy",
            "description": (
                "Un modelo con métricas perfectas casi nunca es bueno: suele estar viendo el "
                "futuro. Cómo detectar filtración en escalados, agregados y particiones."
            ),
            "keywords": "machine learning, validacion, fuga de datos, overfitting",
            "content": (
                "<p>Un accuracy de 0.98 en la primera prueba es motivo de sospecha, no de "
                "festejo. Las fugas de información son el error más frecuente en proyectos "
                "de aprendizaje automático y casi siempre pasan desapercibidas.</p>"
                "<h2>Escalar antes de dividir</h2>"
                "<p>Calcular la media y el desvío sobre el conjunto completo y después "
                "partir en entrenamiento y prueba filtra información del futuro al pasado. La "
                "transformación tiene que ajustarse solo con los datos de entrenamiento y "
                "aplicarse al resto.</p>"
                "<h2>Particiones por tiempo y por entidad</h2>"
                "<p>Cuando el problema predice un evento futuro, la partición aleatoria "
                "mezcla pasado y futuro. Y cuando hay varias filas por usuario, la misma "
                "persona aparece en ambos lados. La división correcta respeta el tiempo y "
                "agrupa por entidad.</p>"
                "<h2>La señal que no debería estar</h2>"
                "<p>Si una variable tiene una importancia sospechosamente alta, conviene "
                "preguntarse cuándo se registra. Cualquier campo que se carga después del "
                "evento a predecir es una fuga segura, aunque esté perfectamente disponible "
                "en la base.</p>"
            ),
        },
        {
            "title": "Métricas para clases desbalanceadas",
            "description": (
                "El accuracy miente cuando solo el 2% de los casos es de la clase que importa. "
                "Precision, recall y la curva que conviene mirar en su lugar."
            ),
            "keywords": "metricas, desbalance, precision, recall, clasificacion",
            "content": (
                "<p>Un clasificador que siempre responde negativo acierta el 98% en un "
                "dataset con 2% de positivos. La métrica está bien calculada y la conclusión "
                "es inútil: el modelo no detecta nada.</p>"
                "<h2>Precision y recall por separado</h2>"
                "<p>La precision responde qué proporción de las alertas son reales. El "
                "recall, qué proporción de los casos reales fue detectada. Se mueven en "
                "sentido contrario y el umbral define el punto de equilibrio, que es una "
                "decisión de producto, no estadística.</p>"
                "<h2>Mirar la curva completa</h2>"
                "<p>La curva de precision y recall muestra el comportamiento en todos los "
                "umbrales posibles. Es más informativa que un único número y permite elegir "
                "un punto según el costo relativo de los dos tipos de error.</p>"
                "<h2>Elegir la métrica con el usuario</h2>"
                "<p>La pregunta correcta no es cuál métrica es mejor, sino qué error le "
                "cuesta más a quien va a usar la predicción. Un equipo de fraude y un equipo "
                "de triage médico eligen distinto aun con el mismo dataset, porque el costo "
                "del falso negativo no es el mismo.</p>"
            ),
        },
        {
            "title": "Poner un modelo en producción: lo que pasa después del endpoint",
            "description": (
                "El despliegue es el comienzo. Cómo versionar características, detectar "
                "deriva y monitorear un modelo que se degrada sin avisar."
            ),
            "keywords": "mlops, deriva, produccion, monitoreo, feature store",
            "content": (
                "<p>Publicar un endpoint que responde predicciones es la parte sencilla. El "
                "problema aparece al mes, cuando los datos de entrada cambian y el modelo "
                "sigue respondiendo con la misma seguridad que el primer día.</p>"
                "<h2>Versionar características</h2>"
                "<p>Un modelo entrenado con una definición de variable y servido con otra "
                "falla en silencio. La solución es tratar el cálculo de características como "
                "código versionado, con la misma definición en los dos caminos y pruebas que "
                "comparen ambos resultados.</p>"
                "<h2>Detectar deriva</h2>"
                "<p>La deriva de entrada se mide comparando la distribución de las variables "
                "con la del entrenamiento. La deriva de desempeño se mide con etiquetas "
                "reales, que llegan con retraso. Ambas series conviene graficarlas desde el "
                "primer día, cuando todavía no hay problema.</p>"
                "<h2>Qué hacer cuando baja</h2>"
                "<p>Tener un plan escrito evita decisiones improvisadas: quién puede "
                "desactivar el modelo, a qué versión se vuelve y cómo se comunica. Ese plan "
                "vale más que un punto más de métrica en la validación.</p>"
            ),
        },
    ],
    "ciberseguridad": [
        {
            "title": "Autenticación con JWT: los errores que se repiten",
            "description": (
                "Tokens eternos, almacenamiento inseguro y falta de revocación: las fallas "
                "más comunes al implementar autenticación basada en tokens firmados."
            ),
            "keywords": "jwt, autenticacion, tokens, cookies, seguridad",
            "content": (
                "<p>JWT es un formato de token firmado, no un sistema de autenticación. La "
                "mayoría de los incidentes no vienen de la firma sino de las decisiones "
                "alrededor: dónde se guarda, cuánto dura y cómo se invalida.</p>"
                "<h2>Tiempos de vida</h2>"
                "<p>Un token de acceso de semanas es cómodo y peligroso: si se filtra, la "
                "ventana de abuso es enorme. El patrón adecuado es un token corto acompañado "
                "de un mecanismo de renovación que sí se pueda revocar.</p>"
                "<h2>Dónde se guarda</h2>"
                "<p>Guardar el token en el almacenamiento local del navegador lo deja al "
                "alcance de cualquier script inyectado. Una cookie con las banderas de "
                "seguridad correspondientes reduce la superficie, siempre junto con "
                "protección contra falsificación de peticiones desde otros sitios.</p>"
                "<h2>Revocación real</h2>"
                "<p>Un token firmado es válido hasta que expira, y eso complica cerrar sesión "
                "o bloquear a un usuario comprometido. La solución práctica es mantener una "
                "lista de identificadores revocados o un contador de versión por usuario que "
                "invalide los tokens anteriores.</p>"
            ),
        },
        {
            "title": "Endurecer las cabeceras HTTP de una aplicación web",
            "description": (
                "Cinco cabeceras que reducen el impacto de ataques comunes, cómo "
                "desplegarlas sin dejar el sitio en blanco y qué verificar después del cambio."
            ),
            "keywords": "cabeceras http, csp, hsts, headers, seguridad web",
            "content": (
                "<p>Las cabeceras de seguridad son la defensa más económica que existe: se "
                "configuran una vez en el servidor o en el CDN y cubren a todos los "
                "usuarios.</p>"
                "<h2>Las que primero conviene activar</h2>"
                "<p>La política de seguridad de contenido limita qué scripts pueden "
                "ejecutarse y es la que más reduce el impacto de una inyección. El transporte "
                "estricto obliga a usar cifrado. La prohibición de enmarcar evita el secuestro "
                "de clics. Sumadas al tipo de contenido estricto y a una política de "
                "referencia, cubren buena parte del terreno.</p>"
                "<h2>Desplegar sin romper</h2>"
                "<p>La política de contenido se despliega primero en modo de reporte: se "
                "recibe lo que se habría bloqueado y se ajusta la lista de orígenes "
                "permitidos. Recién después se activa en modo bloqueante. Sin este paso, el "
                "primer despliegue deja el sitio en blanco.</p>"
                "<h2>Verificar</h2>"
                "<p>Después del cambio conviene revisar las cabeceras reales del sitio en "
                "producción, incluyendo las respuestas de error y las de la API. Es habitual "
                "configurar el servidor principal y olvidar el proxy que sirve los recursos "
                "estáticos.</p>"
            ),
        },
        {
            "title": "Gestión de secretos: sacar las credenciales del repositorio",
            "description": (
                "Un archivo de entorno commiteado sobrevive para siempre en el historial. "
                "Cómo detectar secretos expuestos, rotarlos y adoptar un flujo seguro."
            ),
            "keywords": "secretos, credenciales, rotacion, variables de entorno, git",
            "content": (
                "<p>Un secreto que llegó al historial de git sigue ahí después de borrar el "
                "archivo. La copia existe en los clones, en los respaldos y en cualquier "
                "paquete del proyecto que alguien haya descargado.</p>"
                "<h2>Detectar y rotar</h2>"
                "<p>El primer paso es un barrido del historial buscando patrones de claves y "
                "cadenas de conexión. Lo que aparezca se rota, no se limpia: asumir que "
                "estuvo expuesto es la única postura razonable.</p>"
                "<h2>Flujo de trabajo</h2>"
                "<p>La configuración local vive en un archivo ignorado, y el repositorio "
                "incluye solo un ejemplo con valores vacíos. En los entornos desplegados, los "
                "valores se inyectan desde el gestor de la plataforma o un almacén de "
                "secretos, nunca desde un archivo versionado.</p>"
                "<h2>Rotación periódica y permisos</h2>"
                "<p>Rotar sin planificar produce caídas; planificar sin rotar acumula riesgo. "
                "Un calendario con responsables y credenciales de alcance mínimo reduce el "
                "impacto de cualquier filtración futura, que es la única certeza de esta "
                "lista.</p>"
            ),
        },
    ],
    "hacking-etico": [
        {
            "title": "Reconocimiento pasivo: el primer paso de un pentest web",
            "description": (
                "Dominios, subdominios, tecnologías y empleados expuestos se obtienen sin "
                "tocar el objetivo. Cómo ordenar esa información antes de la prueba activa."
            ),
            "keywords": "reconocimiento, osint, pentest, subdominios, scope",
            "content": (
                "<p>Antes de enviar un solo paquete al objetivo, el reconocimiento pasivo "
                "arma el mapa. Todo lo que se obtiene en esta etapa proviene de fuentes "
                "públicas, así que no genera tráfico atribuible al cliente.</p>"
                "<h2>Alcance primero</h2>"
                "<p>El documento de alcance define qué dominios se pueden tocar y cuáles no. "
                "Sin ese límite escrito, una prueba sobre un dominio hermano deja de ser un "
                "pentest autorizado. Lo que no está en el alcance se reporta como hallazgo, "
                "no se explota.</p>"
                "<h2>Enumeración desde fuentes abiertas</h2>"
                "<p>Los registros de certificados revelan nombres de host que nadie "
                "recordaba. Los registros DNS históricos muestran servicios viejos. Los "
                "repositorios públicos y los perfiles laborales cuentan qué tecnologías usa "
                "el equipo.</p>"
                "<h2>Ordenar la información</h2>"
                "<p>Un inventario simple, con host, tecnología detectada y exposición, evita "
                "repetir trabajo y permite priorizar. La lista de activos olvidados es, casi "
                "siempre, donde aparece el primer acceso.</p>"
            ),
        },
        {
            "title": "Pruebas de inyección SQL en un entorno autorizado",
            "description": (
                "Metodología para confirmar una inyección sin volcar datos completos, "
                "entender el impacto real y reportar con evidencia reproducible."
            ),
            "keywords": "sql injection, pentest, pruebas, impacto, remediacion",
            "content": (
                "<p>La inyección SQL sigue apareciendo en auditorías. Lo que cambia con el "
                "tiempo es el objetivo de la prueba: ya no se trata de extraer la base entera "
                "sino de demostrar el impacto con la menor intrusión posible.</p>"
                "<h2>Confirmar sin dañar</h2>"
                "<p>Un error generado por una comilla puede indicar un problema, pero no lo "
                "prueba. Las técnicas basadas en tiempo confirman la interpretación del motor "
                "con una respuesta medible y sin volcar registros. En producción, cualquier "
                "prueba automática tiene que ir con límites explícitos.</p>"
                "<h2>Medir el impacto</h2>"
                "<p>El hallazgo se reporta con el nivel de acceso alcanzado: lectura, "
                "escritura o ejecución de comandos. También se documentan los permisos del "
                "usuario de base de datos, porque un servicio que solo puede leer un esquema "
                "cambia mucho la severidad.</p>"
                "<h2>La corrección importa</h2>"
                "<p>El mismo informe debe incluir la remediación concreta: consultas "
                "parametrizadas en todos los puntos de entrada, permisos mínimos y validación "
                "de tipos. Un reporte que solo dice que hay que sanitizar la entrada no ayuda "
                "a nadie.</p>"
            ),
        },
        {
            "title": "Cómo reportar una vulnerabilidad sin romper la relación",
            "description": (
                "Severidad, evidencia y plazos: el informe influye tanto como el hallazgo. "
                "Qué incluir para que el equipo arregle en lugar de defenderse."
            ),
            "keywords": "reporte, vulnerabilidad, cvss, severidad, divulgacion",
            "content": (
                "<p>Un hallazgo bien documentado se corrige; uno presentado como amenaza se "
                "discute. La diferencia está en el formato del informe, no en la gravedad del "
                "problema.</p>"
                "<h2>Traducir a impacto de negocio</h2>"
                "<p>Un error técnico se entiende cuando se explica qué puede hacer alguien "
                "con él. No es lo mismo leer falta de control de acceso que leer que "
                "cualquier usuario logueado puede ver las facturas de otro cambiando un "
                "número.</p>"
                "<h2>Evidencia reproducible</h2>"
                "<p>El informe incluye pasos numerados, peticiones exactas y capturas. Con "
                "eso, quien desarrolla reproduce el problema en minutos. Sin eso, la "
                "conversación deriva en preguntas sobre el entorno del auditor.</p>"
                "<h2>Severidad y plazos</h2>"
                "<p>Una escala conocida ayuda a ordenar el trabajo, y un plazo de "
                "divulgación acordado evita la presión innecesaria. La regla es que la "
                "severidad se explica con el impacto y el contexto, no con una etiqueta "
                "suelta al principio del documento.</p>"
            ),
        },
    ],
    "base-de-datos": [
        {
            "title": "Índices compuestos: el orden de las columnas decide",
            "description": (
                "Un índice en el orden equivocado cuesta casi como no tenerlo. Cómo leer el "
                "plan de ejecución y ordenar columnas según las consultas reales."
            ),
            "keywords": "indices, postgresql, explain, rendimiento, consultas",
            "content": (
                "<p>Un índice compuesto se recorre de izquierda a derecha. Por eso el orden "
                "de las columnas no es un detalle de estilo: define qué consultas lo pueden "
                "usar y cuáles no.</p>"
                "<h2>El prefijo más a la izquierda</h2>"
                "<p>Un índice sobre ciudad y fecha sirve para filtrar por ciudad, y para "
                "ciudad más fecha. No sirve para filtrar solo por fecha. Elegir la primera "
                "columna es elegir cuál de las consultas se va a acelerar.</p>"
                "<h2>Leer el plan de ejecución</h2>"
                "<p>La herramienta de análisis muestra si el motor recorre la tabla o usa un "
                "índice, cuántas filas espera leer y dónde se detiene. Un recorrido "
                "secuencial sobre una tabla muy filtrada no es un error en sí: para devolver "
                "el diez por ciento de las filas suele ser más barato.</p>"
                "<h2>Escribir también cuesta</h2>"
                "<p>Cada índice se actualiza en cada inserción y cada borrado. Una tabla con "
                "ocho índices para consultas improvisadas se vuelve lenta para escribir. "
                "Conviene registrar qué índice sostiene qué consulta y eliminar los que nadie "
                "usa.</p>"
            ),
        },
        {
            "title": "Transacciones y niveles de aislamiento con casos reales",
            "description": (
                "Qué se ve y qué no se ve entre transacciones simultáneas. Un recorrido por "
                "los niveles de aislamiento y por los bloqueos que producen interbloqueos."
            ),
            "keywords": "transacciones, aislamiento, bloqueos, postgresql, concurrencia",
            "content": (
                "<p>El nivel de aislamiento define qué anomalías puede observar una "
                "transacción mientras otras escriben. Elegirlo sin entenderlo produce dos "
                "resultados: datos inconsistentes o bloqueos que aparecen solo bajo "
                "carga.</p>"
                "<h2>Lectura confirmada y sus límites</h2>"
                "<p>El nivel por defecto de PostgreSQL garantiza que no se lea una escritura "
                "no confirmada, pero permite que dos lecturas de la misma fila devuelvan "
                "valores distintos. Si un cálculo depende de dos consultas, los números pueden "
                "no cerrar.</p>"
                "<h2>Repetible y serializable</h2>"
                "<p>El nivel repetible congela la foto al inicio de la transacción y hace que "
                "un conflicto de escritura falle en lugar de pisar datos. El serializable "
                "agrega detección de conflictos entre transacciones y obliga a reintentar, lo "
                "que exige que la aplicación tenga un reintento controlado.</p>"
                "<h2>Interbloqueos</h2>"
                "<p>Dos transacciones que bloquean filas en distinto orden terminan en un "
                "interbloqueo que el motor resuelve matando una de ellas. La prevención es de "
                "disciplina: tomar los bloqueos siempre en el mismo orden y mantener las "
                "transacciones cortas.</p>"
            ),
        },
        {
            "title": "Mantenimiento de PostgreSQL: vacuum, bloat y estadísticas",
            "description": (
                "Por qué una tabla que solo crece se vuelve lenta de leer y qué revisar en el "
                "recolector automático antes de que el problema aparezca en producción."
            ),
            "keywords": "postgresql, vacuum, estadisticas, mantenimiento, bloat",
            "content": (
                "<p>PostgreSQL guarda una versión de cada fila y las limpia después. Cuando "
                "ese trabajo no se hace a tiempo, las tablas crecen sin motivo y las consultas "
                "leen páginas con datos muertos.</p>"
                "<h2>Qué hace el recolector automático</h2>"
                "<p>El proceso automático limpia versiones obsoletas y actualiza las "
                "estadísticas con las que el planificador decide cómo ejecutar una consulta. "
                "Con estadísticas viejas, el plan elegido puede ser mucho peor que el que "
                "corresponde al estado real de los datos.</p>"
                "<h2>Detectar inflazón</h2>"
                "<p>Comparar el tamaño real con el tamaño útil estimado muestra cuánto "
                "espacio es basura. Una tabla que declara miles de filas y ocupa diez veces "
                "más de lo esperado suele ser un problema de mantenimiento, no de "
                "diseño.</p>"
                "<h2>Ajustar en lugar de improvisar</h2>"
                "<p>Cada tabla tiene un ritmo de cambio distinto: una tabla de eventos "
                "necesita otro umbral que una tabla de referencia que casi no cambia. Ajustar "
                "los parámetros por tabla y vigilar las transacciones más largas evita la "
                "causa más común de que el recolector no pueda avanzar.</p>"
            ),
        },
    ],
}


def normalize_key(key):
    """Clave relativa al bucket, sin el prefijo que ya aporta la base pública."""
    return key[len(KEY_PREFIX):] if key.startswith(KEY_PREFIX) else key


def is_profile_key(key):
    """True para las claves de perfil, que nunca se tocan en el reset."""
    return normalize_key(key).startswith(PROFILE_PREFIXES)


def category_display_name(slug):
    """Nombre legible a partir del slug (`base-de-datos` → `Base de datos`)."""
    words = [word for word in slug.split("-") if word]
    if not words:
        return slug
    return " ".join([words[0].capitalize()] + words[1:])


def load_categories():
    """Categorías de la base, indexadas por slug.

    No se hardcodean: el reparto se calcula sobre lo que exista. Las claves del
    contenido curado son slugs y se validan contra esta consulta.

    En una base recién migrada las diez categorías no existen (antes llegaban
    del import legacy), así que se crean con un nombre derivado del slug: el
    seed tiene que servir igual en local y en producción.
    """
    categories = {category.slug: category for category in Category.objects.all()}

    for slug in sorted(set(CURATED_POSTS) - set(categories)):
        category, _ = Category.objects.get_or_create(
            slug=slug, defaults={"name": category_display_name(slug)}
        )
        categories[slug] = category

    return categories


def build_plan(categories):
    """Lista de (categoría, datos del post) en el orden en que se van a crear."""
    unknown = sorted(set(CURATED_POSTS) - set(categories))
    if unknown:
        raise SystemExit(
            "El contenido curado menciona categorías que no existen en la base: "
            + ", ".join(unknown)
        )

    plan = []
    for slug, category in categories.items():
        entries = CURATED_POSTS.get(slug, [])
        if len(entries) != 3:
            raise SystemExit(
                f"La categoría '{category.name}' necesita 3 posts curados y tiene {len(entries)}"
            )
        plan.extend((category, entry) for entry in entries)
    return plan


def reset_posts():
    """Borra todos los posts, sus dependencias y las miniaturas asociadas.

    El orden importa: `PostInteraction.comment` es SET_NULL y `Post.thumbnail` es
    SET_NULL, así que borrar en el orden equivocado deja filas huérfanas o
    apuntando a media que ya no existe.
    """
    posts = Post.objects.all()
    post_ids = list(posts.values_list("id", flat=True))
    thumbnail_ids = set(posts.exclude(thumbnail_id=None).values_list("thumbnail_id", flat=True))

    deleted = {
        "posts": len(post_ids),
        "interacciones": PostInteraction.objects.filter(post_id__in=post_ids).count(),
        "vistas": PostView.objects.filter(post_id__in=post_ids).count(),
        "comentarios": Comment.objects.filter(post_id__in=post_ids).count(),
        "likes": PostLike.objects.filter(post_id__in=post_ids).count(),
        "compartidos": PostShare.objects.filter(post_id__in=post_ids).count(),
        "analiticas": PostAnalytics.objects.filter(post_id__in=post_ids).count(),
        "encabezados": Heading.objects.filter(post_id__in=post_ids).count(),
    }

    # Primero lo que cuelga de los comentarios, después los comentarios, después
    # lo que cuelga de los posts, y el post al final.
    PostInteraction.objects.filter(post_id__in=post_ids).delete()
    PostView.objects.filter(post_id__in=post_ids).delete()
    Comment.objects.filter(post_id__in=post_ids).delete()
    PostLike.objects.filter(post_id__in=post_ids).delete()
    PostShare.objects.filter(post_id__in=post_ids).delete()
    PostAnalytics.objects.filter(post_id__in=post_ids).delete()
    Heading.objects.filter(post_id__in=post_ids).delete()
    Post.objects.filter(id__in=post_ids).delete()

    # Filas de `Media` que son miniaturas de posts: las referenciadas por los
    # posts borrados y las que quedaron huérfanas con la clave de posts.
    protected = set(
        UserProfile.objects.exclude(profile_picture=None).values_list(
            "profile_picture_id", flat=True
        )
    ) | set(
        UserProfile.objects.exclude(banner_picture=None).values_list(
            "banner_picture_id", flat=True
        )
    )
    protected |= set(
        Category.objects.exclude(thumbnail=None).values_list("thumbnail_id", flat=True)
    )

    candidates = Media.objects.filter(
        Q(id__in=thumbnail_ids)
        | Q(key__startswith=f"{KEY_PREFIX}{THUMBNAIL_DIRECTORY}/")
        | Q(key__startswith=f"{THUMBNAIL_DIRECTORY}/")
    )
    media_ids = [
        media.id
        for media in candidates
        if media.id not in protected and not is_profile_key(media.key)
    ]
    Media.objects.filter(id__in=media_ids).delete()
    deleted["miniaturas"] = len(media_ids)

    return deleted


def unique_slug(title, used):
    """Slug único dentro del lote y de la base, recortado al largo del campo."""
    base = slugify(title)[:110]
    candidate = base
    suffix = 2
    while candidate in used:
        candidate = f"{base}-{suffix}"
        suffix += 1
    used.add(candidate)
    return base, candidate


def upload_thumbnail(author, slug, storage):
    """Sube el placeholder del post al bucket y devuelve la fila de `Media`.

    La clave sigue el formato que ya usa la app
    (`media/blog/posts/<usuario>/<slug>/<archivo>`), así que el prefijo se
    descuenta antes de escribir y se vuelve a componer al guardar la fila.
    """
    filename = f"{slug}.{THUMBNAIL_EXTENSION}"
    key = f"{KEY_PREFIX}{THUMBNAIL_DIRECTORY}/{author.username}/{slug}/{filename}"

    data, _ = render(key)
    saved = storage.save(normalize_key(key), ContentFile(data))

    return Media.objects.create(
        order=1,
        name=Path(saved).name,
        size=f"{len(data) / 1024:.0f} KB",
        type=THUMBNAIL_MIME,
        key=f"{KEY_PREFIX}{saved}",
        media_type="image",
    )


def sync_headings(post):
    """Guarda una fila de `Heading` por encabezado, igual que el alta de la API.

    Espeja el bloque de `apps/blog/views.py`: recorre el HTML con BeautifulSoup
    y crea una fila por etiqueta h1-h6, con el nivel tomado del nombre del tag y
    el orden de aparición.
    """
    soup = BeautifulSoup(post.content, "html.parser")
    headings = soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])

    for order, heading in enumerate(headings, start=1):
        title = heading.get_text(strip=True)
        Heading.objects.create(
            post=post,
            title=title,
            slug=slugify(title),
            level=int(heading.name[1]),
            order=order,
        )
    return len(headings)


def published_at(index, total):
    """Fecha de publicación repartida hacia atrás en la ventana de la demo."""
    if total <= 1:
        return timezone.now()
    days_ago = SPREAD_DAYS - int(SPREAD_DAYS * index / (total - 1))
    return timezone.now() - timedelta(
        days=days_ago, hours=index % 10, minutes=(index * 13) % 60
    )


def invalidate_caches():
    """Tira las claves de caché de listados y detalles, como hace la API."""
    PostAuthorViews()._invalidate_post_list_cache()
    for pattern in ("post_detail:*", "category_posts:*"):
        # Mismo motivo que en la API: SCAN en lugar de KEYS.
        delete_pattern(pattern)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="borra los posts actuales (y sus miniaturas) antes de sembrar el lote nuevo",
    )
    args = parser.parse_args()

    if not args.reset:
        raise SystemExit(
            "Falta --reset. El script no crea un lote nuevo sobre el anterior: "
            "primero borra los posts existentes con --reset."
        )

    categories = load_categories()
    plan = build_plan(categories)

    authors = list(
        UserAccount.objects.filter(role__in=AUTHOR_ROLES).order_by("username")
    )
    if not authors:
        raise SystemExit(
            f"No hay usuarios con rol {', '.join(AUTHOR_ROLES)} para asignar como autores."
        )

    print(f"Autores disponibles: {', '.join(a.username for a in authors)}")

    deleted = reset_posts()
    print(
        f"Borrado: {deleted['posts']} posts, {deleted['comentarios']} comentarios, "
        f"{deleted['likes']} likes, {deleted['compartidos']} compartidos, "
        f"{deleted['vistas']} vistas, {deleted['interacciones']} interacciones, "
        f"{deleted['analiticas']} analíticas, {deleted['encabezados']} encabezados, "
        f"{deleted['miniaturas']} miniaturas"
    )

    storage = PublicMediaStorage()
    used_slugs = set(Post.objects.values_list("slug", flat=True))
    deduplicated = []
    per_category = {}
    thumbnails = 0
    headings = 0

    try:
        with transaction.atomic():
            for index, (category, entry) in enumerate(plan):
                author = authors[index % len(authors)]
                base, slug = unique_slug(entry["title"], used_slugs)
                if slug != base:
                    deduplicated.append(f"{base} -> {slug}")

                post = Post.objects.create(
                    user=author,
                    title=entry["title"],
                    description=entry["description"],
                    content=entry["content"],
                    keywords=entry["keywords"],
                    slug=slug,
                    category=category,
                    status="published",
                    featured=index in FEATURED_INDEXES,
                    created_at=published_at(index, len(plan)),
                )

                post.thumbnail = upload_thumbnail(author, slug, storage)
                post.save()
                thumbnails += 1

                headings += sync_headings(post)

                per_category[category.name] = per_category.get(category.name, 0) + 1
                print(
                    f"  + [{category.name}] {post.title}  "
                    f"({author.username}, {post.created_at:%Y-%m-%d}, "
                    f"{post.thumbnail.key})"
                )
    except Exception:
        print("Error al sembrar: se revirtió la transacción de la base.")
        raise

    # Los listados y los detalles de los posts borrados quedaron cacheados con
    # los slugs viejos: sin esto la API sigue devolviendo el lote anterior.
    invalidate_caches()

    print("\nResumen")
    print(f"  Posts creados: {len(plan)}")
    for name, count in sorted(per_category.items()):
        print(f"    {name}: {count}")
    print(f"  Miniaturas subidas: {thumbnails}")
    print(f"  Encabezados creados: {headings}")
    featured = Post.objects.filter(featured=True).count()
    print(f"  Posts destacados: {featured}")
    if deduplicated:
        print("  Slugs desduplicados:")
        for item in deduplicated:
            print(f"    {item}")
    else:
        print("  Slugs desduplicados: ninguno")


if __name__ == "__main__":
    main()
