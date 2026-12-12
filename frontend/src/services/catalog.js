export async function getCatalog(occasion, signal) {
  if (!occasion) {
    const response = await fetch('/api/products', { signal })
    if (!response.ok) throw new Error('Catalog request failed')
    return {
      products: await response.json(),
      maxPrice: null,
      keywords: [],
      excluded: [],
    }
  }
  const response = await fetch('/api/recommendations', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ occasion, limit: 200, use_llm: true }),
    signal,
  })
  if (!response.ok) throw new Error('Catalog request failed')
  const data = await response.json()
  return {
    products: data.products,
    llmStatus: data.llm_status,
    semantic: data.semantic,
    maxPrice: data.max_price ?? null,
    keywords: data.keywords ?? [],
    excluded: data.excluded ?? [],
  }
}

export async function getProducts(occasion, signal) {
  const { products } = await getCatalog(occasion, signal)
  return products
}
