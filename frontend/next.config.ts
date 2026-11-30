import type { NextConfig } from 'next';

/**
 * Host público de la media (CloudFront, dominio público de R2, MinIO...).
 * Sale de MEDIA_PUBLIC_BASE_URL para que el mismo build sirva con cualquier
 * proveedor; si no está definida, no se agrega el patrón.
 */
const mediaPattern = (() => {
  // Mismo orden que el backend (core/storage_urls.public_base_url): la base
  // explícita gana; si no está, se usa el dominio del CDN ya configurado.
  const configured = process.env.MEDIA_PUBLIC_BASE_URL;
  const cdn = process.env.AWS_CLOUDFRONT_DOMAIN;
  const base = configured || (cdn ? `https://${cdn}` : '');
  if (!base) return null;
  try {
    const { protocol, hostname } = new URL(base);
    const scheme = protocol.replace(':', '');
    if (scheme !== 'http' && scheme !== 'https') return null;
    return { protocol: scheme, hostname, pathname: '**' } as const;
  } catch {
    return null;
  }
})();

const nextConfig: NextConfig = {
  reactStrictMode: false,
  images: {
    remotePatterns: [
      ...(mediaPattern ? [mediaPattern] : []),
      {
        protocol: 'https',
        hostname: 'images.unsplash.com',
        pathname: '**',
      },
    ],
  },
};

export default nextConfig;
