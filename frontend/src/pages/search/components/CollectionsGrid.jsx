import CollectionCard from './CollectionCard'

function Loading() {
  return (
    <div className="flex items-center justify-center py-20 gap-3 text-sm" style={{ color: 'rgba(167,139,250,0.5)' }}>
      <svg className="animate-spin" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
        <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
      </svg>
      Loading collections...
    </div>
  )
}

// тот же вид, что у ошибки загрузки лотов в коллекции
function Failed({ onRetry }) {
  return (
    <div style={{
      background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.2)',
      borderRadius: 14, padding: '16px', color: '#f87171', fontSize: 13, marginTop: 12,
      display: 'flex', flexDirection: 'column', gap: 12, alignItems: 'center', textAlign: 'center',
    }}>
      <span>Failed to load collections. Please try again.</span>
      <button
        onClick={onRetry}
        style={{
          padding: '7px 20px', borderRadius: 999, fontSize: 12, fontWeight: 600,
          background: 'rgba(239,68,68,0.15)', border: '1px solid rgba(239,68,68,0.3)',
          color: '#f87171', cursor: 'pointer',
        }}
      >Try again</button>
    </div>
  )
}

/* Плитки коллекций на экране Search: загрузка, ошибка или сами коллекции (items — уже отобранные). */
export default function CollectionsGrid({ loading, failed, items, trends, onRetry, onPick }) {
  if (loading) return <Loading />
  if (failed) return <Failed onRetry={onRetry} />
  return (
    <div className="grid grid-cols-4 gap-2">
      {items.map((col) => (
        <CollectionCard
          key={col.address || col.name}
          col={col}
          isNew={col.is_new === true}
          trend={trends[col.name]}
          onClick={() => onPick(col)}
        />
      ))}

      {items.length === 0 && (
        <div className="col-span-4 flex justify-center py-16">
          <p className="text-gray-600 text-sm">Nothing found</p>
        </div>
      )}
    </div>
  )
}
