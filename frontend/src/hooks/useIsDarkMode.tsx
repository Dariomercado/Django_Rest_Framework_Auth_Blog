import { useTheme } from 'next-themes';
import { useEffect, useState } from 'react';

const useIsDarkMode = () => {
  // `theme` puede ser 'system': comparar solo contra 'dark' da falso aunque
  // el sistema este en oscuro. `resolvedTheme` es el tema que se aplica.
  const { resolvedTheme } = useTheme();
  const [mounted, setMounted] = useState<boolean>(false);
  const [isDarkMode, setIsDarkMode] = useState<boolean>(false);

  // Este efecto asegura que el componente esté montado antes de evaluar el tema
  useEffect(() => {
    setMounted(true);
  }, []);

  // Este efecto actualiza el valor booleano con el tema resuelto
  useEffect(() => {
    if (mounted) {
      setIsDarkMode(resolvedTheme === 'dark');
    }
  }, [resolvedTheme, mounted]);

  return isDarkMode;
};

export default useIsDarkMode;
