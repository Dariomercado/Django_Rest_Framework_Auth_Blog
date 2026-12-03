import useIsDarkMode from '@/hooks/useIsDarkMode';
import { MoonLoader } from 'react-spinners';

interface ComponentProps {
  color?: string;
  size?: number;
}

export default function LoadingMoon({ color, size = 16 }: ComponentProps) {
  const isDarkMode = useIsDarkMode();

  // Precedencia corregida: `a || b ? x : y` evaluaba siempre la rama falsa
  // por la union con `isDarkMode`; el spinner negro quedaba invisible sobre
  // el fondo oscuro. El color explicito del caller gana, si no, decide el tema.
  const loaderColor = color || (isDarkMode ? '#fff' : '#000');

  return (
    <div className="flex h-full w-full items-center justify-center">
      <MoonLoader color={loaderColor} size={size} />
    </div>
  );
}

LoadingMoon.defaultProps = {
  size: 16,
  color: '',
};
