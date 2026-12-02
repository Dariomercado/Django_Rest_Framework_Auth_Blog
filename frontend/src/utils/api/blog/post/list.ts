import buildQueryString from '@/utils/buildQuerystring';

export interface FetchPostsProps {
  p: number;
  page_size: number;
  search?: string;
  sorting?: string;
  ordering?: string;
  author?: string;
  is_featured?: boolean | null;
  categories?: string[];
}

export default async function fetchPosts(props: FetchPostsProps) {
  try {
    const res = await fetch(`/api/blog/post/list?${buildQueryString(props)}`);
    const data = await res.json().catch(() => null);

    // 200 y 404 traen payload util (404 es "no hay posts", no una falla).
    if (res.status === 200 || res.status === 404) {
      return data;
    }
  } catch (e) {
    return null;
  }

  // Sin payload: red caida, 500 o cuerpo que no es JSON. El llamador lo trata
  // como listado vacio y no muestra alarma roja.
  return null;
}
