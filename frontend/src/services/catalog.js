export async function getProducts(occasion, signal) {
  const path = occasion
    ? '/api/recommendations?' + new URLSearchParams({ occasion, limit: 200 })
    : '/api/products'
  const response = await fetch(path, { signal })
  if (!response.ok) throw new Error('Catalog request failed')
  const data = await response.json()
  return occasion ? data.products : data
}
