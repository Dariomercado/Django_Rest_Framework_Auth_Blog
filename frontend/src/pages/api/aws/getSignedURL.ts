import { S3Client, PutObjectCommand } from '@aws-sdk/client-s3';
import { getSignedUrl } from '@aws-sdk/s3-request-presigner';
import type { NextApiRequest, NextApiResponse } from 'next';

import parseCookies from '@/utils/cookies/parseCookies';

/**
 * Cliente S3 del servidor de Next. Con un proveedor compatible con S3 que no
 * es AWS (Cloudflare R2, Backblaze B2, MinIO) hay que fijar el endpoint y, si
 * el endpoint no sirve buckets por subdominio, el direccionamiento por path.
 * `AWS_S3_ADDRESSING_STYLE` es el mismo knob que lee el backend: un solo valor
 * para los dos lados.
 */
const endpoint = process.env.AWS_S3_ENDPOINT_URL;

const s3 = new S3Client({
  region: process.env.AWS_S3_REGION || 'us-east-1',
  ...(endpoint
    ? {
        endpoint,
        forcePathStyle: process.env.AWS_S3_ADDRESSING_STYLE === 'path',
      }
    : {}),
  credentials: {
    accessKeyId: `${process.env.AWS_ACCESS_KEY_ID}`,
    secretAccessKey: `${process.env.AWS_SECRET_ACCESS_KEY}`,
  },
});

/**
 * Prefijo histórico de las claves del bucket. Tiene que coincidir con
 * `MEDIA_LOCATION` del backend, que es quien valida la clave al registrarla.
 */
const MEDIA_LOCATION = 'media';
const MAX_KEY_LENGTH = 200;

type ResponseData = {
  results?: string;
  error?: string;
};

/**
 * Carpetas donde un usuario puede escribir, siempre con su propio username.
 * Es la misma regla que aplica `apps/media/keys.py` del lado del backend.
 */
function ownUploadPrefixes(username: string): string[] {
  return [
    `${MEDIA_LOCATION}/users/pictures/${username}/`,
    `${MEDIA_LOCATION}/users/banners/${username}/`,
    `${MEDIA_LOCATION}/blog/posts/${username}/`,
  ];
}

/**
 * Caracteres que rompen una URL o permiten escapar de la carpeta del usuario.
 *
 * Se compara por código en lugar de usar un rango en una expresión regular:
 * `no-control-regex` rechaza los caracteres de control literales y el build de
 * Next corre ESLint sobre este archivo.
 */
function hasUnsafeCharacters(key: string): boolean {
  return Array.from(key).some((char) => {
    const code = char.codePointAt(0) ?? 0;

    // Controles C0 y DEL.
    if (code < 0x20 || code === 0x7f) return true;
    // Barra invertida, `?` y `#`: rompen la ruta del objeto.
    if (char === '\\' || char === '?' || char === '#') return true;

    return false;
  });
}

function isOwnUploadKey(key: unknown, username: string): key is string {
  if (typeof key !== 'string' || !key) return false;
  if (key !== key.trim() || key.length > MAX_KEY_LENGTH) return false;
  if (hasUnsafeCharacters(key)) return false;

  const prefix = ownUploadPrefixes(username).find((candidate) =>
    key.startsWith(candidate)
  );
  if (!prefix) return false;

  const remainder = key.slice(prefix.length);
  if (!remainder) return false;

  return remainder
    .split('/')
    .every((segment) => segment !== '' && segment !== '.' && segment !== '..');
}

/**
 * Resuelve el username del dueño de la sesión contra el backend: el cliente no
 * puede elegir bajo qué carpeta sube.
 */
async function currentUsername(accessToken: string): Promise<string | null> {
  const apiRes = await fetch(`${process.env.API_URL}/auth/users/me/`, {
    headers: {
      Accept: 'application/json',
      Authorization: `JWT ${accessToken}`,
      'API-Key': `${process.env.BACKEND_API_KEY}`,
    },
  });

  if (!apiRes.ok) return null;

  const data = await apiRes.json();
  const username = data?.username;

  return typeof username === 'string' && username ? username : null;
}

export default async function handler(req: NextApiRequest, res: NextApiResponse<ResponseData>) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', ['POST']);
    return res.status(405).json({
      error: `Method ${req.method} not allowed`,
    });
  }

  const cookies = parseCookies(req.headers.cookie || '');
  const accessToken = cookies.access;

  if (!accessToken) {
    return res.status(401).json({ error: 'User unauthorized to make this request' });
  }

  const { key, bucket } = req.body;

  if (!key) {
    return res.status(400).json({ error: 'key is required' });
  }

  let username: string | null = null;

  try {
    username = await currentUsername(accessToken);
  } catch {
    return res.status(502).json({ error: 'Could not validate the session' });
  }

  if (!username) {
    return res.status(401).json({ error: 'User unauthorized to make this request' });
  }

  // Sin esta validación cualquiera con una sesión podía subir archivos a
  // cualquier prefijo del bucket, incluida la carpeta de otro usuario.
  if (!isOwnUploadKey(key, username)) {
    return res.status(403).json({ error: 'key must be inside your own folder' });
  }

  // El bucket sale del entorno cuando está configurado, así el cliente no
  // puede elegir a qué bucket se sube.
  const targetBucket = process.env.AWS_S3_BUCKET_NAME || bucket;

  if (!targetBucket) {
    return res.status(500).json({ error: 'AWS_S3_BUCKET_NAME is not configured' });
  }

  const command = new PutObjectCommand({
    Bucket: targetBucket,
    Key: key,
  });

  const signedUrl = await getSignedUrl(s3, command, { expiresIn: 3600 });

  return res.status(200).json({ results: signedUrl });
}
