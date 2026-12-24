/** The red box under a page header; renders nothing without a message. */
export function ErrorBanner({ message }: { message: string }) {
  if (!message) return null
  return (
    <div className="mx-6 mt-4 rounded border border-red-800 bg-red-950/50 px-4 py-2 text-sm text-red-300">
      ⚠️ {message}
    </div>
  )
}
