import { API_PATHS } from '@/constants/apiPaths'
import { get, post, request } from '@/utils/request'
import type { Job, JobInput, JobRun } from '@/types/schedule'

export const scheduleService = {
  list: () => get<Job[]>(API_PATHS.JOBS),

  create: (job: JobInput) => post<Job>(API_PATHS.JOBS, job),

  update: (id: number, job: JobInput) =>
    request<Job>(API_PATHS.JOB_BY_ID(id), { method: 'PUT', body: job }),

  remove: (id: number) => request<null>(API_PATHS.JOB_BY_ID(id), { method: 'DELETE' }),

  // 202: the job runs in the background; its outcome shows up in list() and runs().
  runNow: (id: number) => post<JobRun>(API_PATHS.JOB_RUN(id)),

  runs: (limit = 30) => get<JobRun[]>(API_PATHS.JOB_RUNS, { limit }),
}
