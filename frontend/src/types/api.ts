// Standard response envelope — mirrors backend app/schemas/common.py.

export interface PaginationMeta {
  total: number;
  page: number;
  limit: number;
  pages: number;
}

export interface ResponseMeta {
  pagination?: PaginationMeta | null;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface ApiResponse<T> {
  success: boolean;
  data: T | null;
  error: ApiErrorDetail | null;
  meta?: ResponseMeta | null;
}

export interface Paginated<T> {
  items: T[];
  meta: PaginationMeta;
}
