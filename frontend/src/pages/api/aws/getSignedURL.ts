import { S3Client, PutObjectCommand } from '@aws-sdk/client-s3';
import { getSignedUrl } from '@aws-sdk/s3-request-presigner';
import type { NextApiRequest, NextApiResponse } from 'next';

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

type ResponseData = {
  results?: string;
  error?: string;
};

export default async function handler(req: NextApiRequest, res: NextApiResponse<ResponseData>) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', ['POST']);
    return res.status(405).json({
      error: `Method ${req.method} not allowed`,
    });
  }

  const { key, bucket } = req.body;

  if (!key) {
    return res.status(400).json({ error: 'key is required' });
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
