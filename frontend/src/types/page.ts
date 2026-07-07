/** Shared pagination type, mirrors the backend PageResponse<T>. */
export interface PageResult<T> {
  content: T[]
  page: number
  size: number
  total_elements: number
  total_pages: number
}
