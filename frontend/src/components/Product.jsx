import { useEffect, useRef, useState } from 'react'
import { Heart, X } from 'lucide-react'

import unavailable from '../assets/unavailable.json'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
})

function Photo({ product, detail = false }) {
  const [index, setIndex] = useState(0)
  const [loaded, setLoaded] = useState(false)
  // Skip only the exact URLs verified as missing in this export.
  const scene = product.images.map((url) => unavailable[url]).find(Boolean) ?? 'present'
  const url = product.images.filter((src) => !unavailable[src])[index]
  return (
    <div className="photo">
      {!loaded && (
        <img
          src={'/images/' + scene + '.webp'}
          alt={'Illustration of ' + product.title}
          loading={detail ? 'eager' : 'lazy'}
        />
      )}
      {url && (
        <img
          className={loaded ? '' : 'pending'}
          src={url}
          alt={product.title}
          referrerPolicy="no-referrer"
          loading={detail ? 'eager' : 'lazy'}
          onLoad={() => setLoaded(true)}
          onError={() => setIndex((i) => i + 1)}
        />
      )}
      {detail && !loaded && <small>Illustrative image</small>}
    </div>
  )
}

export function ProductCard({ product, saved, onSave, onOpen }) {
  return (
    <article>
      <button className="open-product" onClick={onOpen} aria-label={'View ' + product.title}>
        <Photo product={product} />
        <span className="category">{product.category}</span>
        <span className="product-name">{product.title}</span>
        <span className="description">{product.description || product.brand}</span>
        {product.price != null && <strong>{currency.format(product.price)}</strong>}
      </button>
      <button
        className="heart icon-button"
        aria-label={'Save ' + product.title}
        aria-pressed={saved}
        onClick={onSave}
      >
        <Heart size={19} fill={saved ? 'currentColor' : 'none'} />
      </button>
    </article>
  )
}

export function ProductDialog({ product, saved, onSave, onClose }) {
  const dialog = useRef(null)
  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => element.close()
  }, [])
  return (
    <dialog
      ref={dialog}
      aria-labelledby="product-title"
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === dialog.current) onClose()
      }}
    >
      <div className="detail">
        <button className="close icon-button" aria-label="Close details" onClick={onClose}>
          <X size={20} />
        </button>
        <Photo product={product} detail />
        <div className="information">
          <span className="category">{product.category}</span>
          <h2 id="product-title">{product.title}</h2>
          {product.brand && <span>By {product.brand}</span>}
          {product.price != null && <strong>{currency.format(product.price)}</strong>}
          <p>{product.description}</p>
          <button className="primary" onClick={onSave} aria-pressed={saved}>
            <Heart size={18} fill={saved ? 'currentColor' : 'none'} />
            {saved ? 'Saved to your gifts' : 'Save gift'}
          </button>
        </div>
      </div>
    </dialog>
  )
}
