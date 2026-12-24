import { API_PATHS } from '@/constants/apiPaths'
import { get, post } from '@/utils/request'
import type { VcpReport } from '@/types/scan'

export const scanService = {
  getReport: () => get<VcpReport>(API_PATHS.VCP_SCAN),

  // 202: the scan takes a few minutes; poll getReport() until run.status leaves "running".
  start: () => post<VcpReport>(API_PATHS.VCP_SCAN),
}
