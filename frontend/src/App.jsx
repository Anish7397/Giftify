import { useEffect, useRef, useState } from 'react'
import {
  ArrowDownUp,
  BriefcaseBusiness,
  Cake,
  ChevronDown,
  Flame,
  Gem,
  Gift,
  Heart,
  Search,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-react'
import { ProductCard, ProductDialog } from './components/Product'
import { getCatalog } from './services/catalog'

const shortcuts = [
  ['Birthday', Cake],
  ['Anniversary', Heart],
  ['Wedding', Gem],
  ['Diwali', Flame],
  ['Office Party', BriefcaseBusiness],
]
const occasions = [
  ...shortcuts.map(([name]) => name),
  'Housewarming',
  'Baby Shower',
  'Valentine’s Day',
  'Engagement',
  'Graduation',
  'Christmas',
  'Holi',
]
const storageKey = 'giftify.saved'
const pageSize = 12

function readSaved() {
  try {
    const ids = JSON.parse(localStorage.getItem(storageKey))
    if (Array.isArray(ids)) return ids.filter((id) => typeof id === 'string')
  } catch {
    /* Private browsing may block storage. */
  }
  return []
}

function Header({ view, navigate, count }) {
  const menu = useRef(null)
  return (
    <header className="wrap">
      <button className="logo" onClick={() => navigate('discover')}>
        <img src="/gift.svg" alt="" width="34" height="34" />
        Giftify
      </button>
      <nav aria-label="Gift browsing">
        <button className={view === 'discover' ? 'active' : ''} onClick={() => navigate('discover')}>
          Discover
        </button>
        <button className={view === 'all' ? 'active' : ''} onClick={() => navigate('all')}>
          All gifts
        </button>
        <div className="menu">
          <button popoverTarget="occasions" className={view === 'search' ? 'active' : ''}>
            Occasions <ChevronDown size={15} />
          </button>
          <div id="occasions" ref={menu} popover="auto">
            {occasions.map((name) => (
              <button
                key={name}
                onClick={() => {
                  menu.current.hidePopover()
                  navigate('search', name)
                }}
              >
                {name}
              </button>
            ))}
          </div>
        </div>
      </nav>
      <button
        className={'saved ' + (view === 'saved' ? 'active' : '')}
        onClick={() => navigate('saved')}
      >
        <Heart size={20} /> Saved gifts {count > 0 && <span>{count}</span>}
      </button>
    </header>
  )
}

function Finder({ value, setValue, occasion, navigate }) {
  const input = useRef(null)
  function submit(e) {
    e.preventDefault()
    if (value.trim()) navigate('search', value.trim())
    else input.current.focus()
  }
  return (
    <section className="finder" aria-label="Gift finder">
      <h1>
        Gifts for every <em>occasion</em>
      </h1>
      <p>Tell us what you’re celebrating and we’ll find gifts to match.</p>
      <form role="search" onSubmit={submit}>
        <Search size={22} aria-hidden />
        <input
          aria-label="Occasion"
          ref={input}
          placeholder="Enter an occasion"
          value={value}
          maxLength={300}
          onChange={(e) => setValue(e.target.value)}
          required
          pattern=".*\S.*"
          title="Enter an occasion"
        />
        {value && (
          <button
            className="clear"
            type="button"
            aria-label="Clear occasion"
            onClick={() => {
              if (occasion) navigate('discover')
              else setValue('')
              input.current.focus()
            }}
          >
            <X size={18} />
          </button>
        )}
        <button className="primary">
          <Sparkles size={18} />
          Find gifts
        </button>
      </form>
      <div className="shortcuts">
        {shortcuts.map(([name, Icon]) => (
          <button
            key={name}
            aria-pressed={occasion.toLowerCase() === name.toLowerCase()}
            onClick={() => navigate('search', name)}
          >
            <Icon size={16} />
            {name}
          </button>
        ))}
      </div>
    </section>
  )
}

function Collection({ view, occasion, products, maxPrice, excluded, keywords, llmStatus, semantic, saved, toggle, navigate }) {
  const [category, setCategory] = useState('')
  const [price, setPrice] = useState('')
  const [sort, setSort] = useState('')
  const [filters, setFilters] = useState(false)
  const [visible, setVisible] = useState(pageSize)
  const [selected, setSelected] = useState(null)
  const heading = {
    discover: 'Featured gifts',
    all: 'All gifts',
    saved: 'Saved gifts',
    search: 'Gifts for ' + occasion,
  }[view]
  let items = products
  if (view === 'discover') items = products.slice(0, pageSize)
  if (view === 'saved') items = products.filter((p) => saved.includes(p.id))
  const categories = [...new Set(items.map((p) => p.category))].sort()
  const filtered = items.filter(
    (p) =>
      (!category || category === p.category) &&
      (!price || (p.price != null && p.price <= Number(price))),
  )
  if (sort) {
    filtered.sort((a, b) => {
      if (a.price == null || b.price == null) return Number(a.price == null) - Number(b.price == null)
      return sort === 'asc' ? a.price - b.price : b.price - a.price
    })
  }
  const filterCount = Number(!!category) + Number(!!price)
  function reset() {
    setCategory('')
    setPrice('')
    setVisible(pageSize)
  }

  const notes = []
  if (view === 'search') {
    if (llmStatus === 'used') {
      notes.push(keywords.length ? 'Grok suggested ' + keywords.join(', ') : 'Grok interpreted your request')
    } else {
      notes.push(semantic ? 'Local semantic search' : 'Local text search')
      if (llmStatus === 'cursor_key' || llmStatus === 'missing_key') {
        notes.push('Grok requires an xAI inference key')
      } else if (!['off', 'disabled', 'no_intent'].includes(llmStatus)) {
        notes.push('Grok unavailable for this search')
      }
    }
  }
  if (maxPrice != null) notes.push(`Up to ₹${Number(maxPrice).toLocaleString('en-IN')}`)
  if (excluded.length) notes.push(`Excluding ${excluded.join(', ')}`)

  return (
    <section className="wrap results" aria-label="Gift results">
      <div className="toolbar">
        <h2 aria-live="polite">{heading}</h2>
        <span className="sr-only" role="status">
          {filtered.length} gifts
        </span>
        {items.length > 0 && (
          <div className="actions">
            <button aria-expanded={filters} onClick={() => setFilters(!filters)}>
              <SlidersHorizontal size={16} />
              Filters {filterCount > 0 && '(' + filterCount + ')'}
            </button>
            <label className="sort">
              <ArrowDownUp size={16} />
              <span>
                {sort ? (sort === 'asc' ? 'Price: low to high' : 'Price: high to low') : 'Sort by'}
              </span>
              <ChevronDown size={15} />
              <select aria-label="Sort by" value={sort} onChange={(e) => setSort(e.target.value)}>
                <option value="">{occasion ? 'Relevance' : 'Featured first'}</option>
                <option value="asc">Price: low to high</option>
                <option value="desc">Price: high to low</option>
              </select>
            </label>
          </div>
        )}
      </div>
      {view === 'search' && notes.length > 0 && (
        <p className="search-note">{notes.join(' · ')}</p>
      )}
      {filters && items.length > 0 && (
        <div className="filters">
          <label>
            Category
            <select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value)
                setVisible(pageSize)
              }}
            >
              <option value="">All categories</option>
              {categories.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>
            Budget
            <select
              value={price}
              onChange={(e) => {
                setPrice(e.target.value)
                setVisible(pageSize)
              }}
            >
              <option value="">Any price</option>
              {[500, 1000, 1500, 2000, 3000, 5000].map((n) => (
                <option key={n} value={n}>
                  Up to ₹{n.toLocaleString('en-IN')}
                </option>
              ))}
            </select>
          </label>
          <button disabled={!filterCount} onClick={reset}>
            Reset filters
          </button>
        </div>
      )}
      {filtered.length > 0 ? (
        <>
          <div className="grid">
            {filtered.slice(0, visible).map((p) => (
              <ProductCard
                key={p.id}
                product={p}
                saved={saved.includes(p.id)}
                onSave={() => toggle(p.id)}
                onOpen={() => setSelected(p)}
              />
            ))}
          </div>
          {filtered.length > visible && (
            <button className="more" onClick={() => setVisible(visible + pageSize)}>
              Show more gifts <ChevronDown size={16} />
            </button>
          )}
          {view === 'discover' && products.length > pageSize && (
            <button className="more" onClick={() => {
              navigate('all')
              window.scrollTo(0, 0)
            }}>Browse all gifts</button>
          )}
        </>
      ) : (
        <div className="empty" role="status">
          <Gift size={32} />
          {items.length ? (
            <>
              <h3>No gifts match these filters</h3>
              <button className="primary" onClick={reset}>
                Clear filters
              </button>
            </>
          ) : (
            <>
              <h3>{view === 'saved' ? 'No saved gifts yet' : 'No matching gifts found'}</h3>
              <p>
                {view === 'saved'
                  ? 'Tap the heart on a gift to keep it here.'
                  : 'Try another occasion, like Birthday or Diwali.'}
              </p>
              <button className="primary" onClick={() => navigate('discover')}>
                Explore featured gifts
              </button>
            </>
          )}
        </div>
      )}
      {selected && (
        <ProductDialog
          product={selected}
          saved={saved.includes(selected.id)}
          onSave={() => toggle(selected.id)}
          onClose={() => setSelected(null)}
        />
      )}
    </section>
  )
}

export default function App() {
  const [value, setValue] = useState('')
  const [request, setRequest] = useState({ view: 'discover', occasion: '' })
  const [catalog, setCatalog] = useState(null)
  const [error, setError] = useState(false)
  const [saved, setSaved] = useState(readSaved)
  const { view, occasion } = request

  function navigate(view, occasion = '') {
    setValue(occasion)
    setError(false)
    setCatalog(null)
    setRequest({ view, occasion })
  }

  useEffect(() => {
    const controller = new AbortController()
    getCatalog(request.occasion, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setCatalog(data)
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true)
      })
    return () => controller.abort()
  }, [request])

  function toggle(id) {
    const next = saved.includes(id) ? saved.filter((item) => item !== id) : [...saved, id]
    setSaved(next)
    try {
      localStorage.setItem(storageKey, JSON.stringify(next))
    } catch {
      /* Keep in memory. */
    }
  }

  return (
    <>
      <Header view={view} navigate={navigate} count={saved.length} />
      <main>
        <Finder value={value} setValue={setValue} occasion={occasion} navigate={navigate} />
        {error ? (
          <div className="empty" role="alert">
            <h3>We couldn’t load the gifts</h3>
            <button className="primary" onClick={() => navigate(view, occasion)}>
              Try again
            </button>
          </div>
        ) : catalog ? (
          <Collection
            view={view}
            occasion={occasion}
            products={catalog.products}
            maxPrice={catalog.maxPrice}
            keywords={catalog.keywords}
            llmStatus={catalog.llmStatus}
            semantic={catalog.semantic}
            excluded={catalog.excluded}
            saved={saved}
            toggle={toggle}
            navigate={navigate}
          />
        ) : (
          <div className="wrap grid skeleton" role="status" aria-label="Loading gifts">
            <div />
            <div />
            <div />
            <div />
          </div>
        )}
      </main>
      <footer className="wrap">Giftify · Some images are illustrative.</footer>
    </>
  )
}
