import { useCallback, useEffect, useState } from 'react'
import { ErrorBanner, Loading, PageHeader } from '@/components'
import { CARD_CLS, PRIMARY_BUTTON_CLS } from '@/constants/styles'
import { JobForm, JobList, RunLog } from '@/features/schedule'
import { isRunning } from '@/features/schedule/describe'
import { NEW_JOB, draftFromJob, toInput } from '@/features/schedule/draft'
import { usePolling } from '@/hooks/usePolling'
import { metaService, scheduleService } from '@/services'
import { errorText } from '@/utils/format'
import type { RootInfo } from '@/types/analysis'
import type { Job, JobInput, JobRun } from '@/types/schedule'

export default function SchedulePage() {
  const [info, setInfo] = useState<RootInfo | null>(null)
  const [jobs, setJobs] = useState<Job[] | null>(null)
  const [runs, setRuns] = useState<JobRun[]>([])
  const [editing, setEditing] = useState<Job | 'new' | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    const [jobList, runList] = await Promise.all([scheduleService.list(), scheduleService.runs()])
    setJobs(jobList)
    setRuns(runList)
  }, [])

  useEffect(() => {
    void (async () => {
      try {
        const [root] = await Promise.all([metaService.getRoot(), load()])
        setInfo(root)
      } catch (e) {
        setError(errorText(e))
      }
    })()
  }, [load])

  const poll = useCallback(() => {
    load().catch(() => {
      /* background refresh: the next one tries again */
    })
  }, [load])
  usePolling(poll, jobs?.some(isRunning) ?? false)

  /** Save one change and reload; resolves to false (with the reason shown) when it was refused. */
  const save = async (change: () => Promise<unknown>): Promise<boolean> => {
    setSaving(true)
    setError('')
    try {
      await change()
      await load()
      return true
    } catch (e) {
      setError(errorText(e))
      return false
    } finally {
      setSaving(false)
    }
  }

  const submit = async (job: JobInput) => {
    const saved = await save(() =>
      editing === 'new' || editing === null
        ? scheduleService.create(job)
        : scheduleService.update(editing.id, job),
    )
    if (saved) setEditing(null)
  }

  const remove = (job: Job) => {
    if (window.confirm(`刪除排程「${job.name}」?`)) void save(() => scheduleService.remove(job.id))
  }

  return (
    <>
      <PageHeader
        title="排程"
        description="後端開著的時候才會執行。時間到了但後端沒開,下次啟動後約一分鐘會補跑最近的一次(每個排程可以各自關掉)。同時到期的會依序執行。"
      >
        <button onClick={() => setEditing('new')} disabled={editing !== null} className={PRIMARY_BUTTON_CLS}>
          新增排程
        </button>
      </PageHeader>

      <ErrorBanner message={error} />

      <main className="space-y-6 px-6 py-6">
        {editing && (
          <JobForm
            key={editing === 'new' ? 'new' : editing.id}
            title={editing === 'new' ? '新增排程' : `編輯「${editing.name}」`}
            initial={editing === 'new' ? NEW_JOB : draftFromJob(editing)}
            info={info}
            saving={saving}
            onSubmit={(job) => void submit(job)}
            onCancel={() => setEditing(null)}
          />
        )}

        {!jobs ? (
          !error && <Loading label="載入排程…" />
        ) : (
          <>
            {jobs.length === 0 ? (
              <div className={`${CARD_CLS} py-12 text-center text-sm text-slate-500`}>
                還沒有排程,按右上角「新增排程」。
              </div>
            ) : (
              <JobList
                jobs={jobs}
                busy={saving}
                onToggle={(job) =>
                  void save(() => scheduleService.update(job.id, { ...toInput(job), enabled: !job.enabled }))
                }
                onRun={(job) => void save(() => scheduleService.runNow(job.id))}
                onEdit={setEditing}
                onRemove={remove}
              />
            )}
            <RunLog runs={runs} />
          </>
        )}
      </main>
    </>
  )
}
