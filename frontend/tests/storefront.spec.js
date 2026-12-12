import { test, expect } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Featured gifts' })).toBeVisible()
})

test('search shows ranked cards below the input and supports no match recovery', async ({ page }) => {
  const input = page.getByRole('textbox', { name: 'Occasion' })
  await input.fill('Diwali')
  await page.getByRole('button', { name: 'Find gifts' }).click()
  const first = page.locator('article').first()
  await expect(first).toContainText('Diwali Luxury Gift Hampers')
  await expect(first.locator('.description')).not.toBeEmpty()
  await expect(first.locator('.category')).toHaveText('Festive hampers')
  await expect(first.locator('img')).toBeVisible()
  expect((await first.boundingBox()).y).toBeGreaterThan((await input.boundingBox()).y)
  await input.fill('moonwalk picnic')
  await input.press('Enter')
  await expect(page.getByText('No matching gifts found')).toBeVisible()
  await page.getByText('Explore featured gifts').click()
  await expect(page.locator('article')).toHaveCount(12)
})

test('details, saving, persistence and removing a gift', async ({ page }) => {
  const title = await page.locator('article .product-name').first().innerText()
  await page.getByRole('button', { name: 'View ' + title, exact: true }).first().click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await dialog.getByText('Save gift').click()
  await page.keyboard.press('Escape')
  await expect(dialog).not.toBeVisible()
  await page.reload()
  await page.getByText('Saved gifts').click()
  await expect(page.locator('article')).toHaveCount(1)
  await page.getByLabel('Save ' + title, { exact: true }).click()
  await expect(page.getByText('No saved gifts yet')).toBeVisible()
})

test('shortcuts, filters, sort, menu and pagination', async ({ page }) => {
  await page.getByRole('button', { name: 'Birthday', exact: true }).click()
  await expect(page.getByText('Gifts for Birthday')).toBeVisible()
  await page.getByText('Filters').click()
  await page.getByLabel('Category').selectOption('Flowers')
  await page.getByLabel('Budget').selectOption('500')
  await expect(page.locator('article')).toHaveCount(1)
  await page.getByText('Reset filters').click()
  await page.getByLabel('Sort by').selectOption('asc')
  const prices = await page.locator('article strong').allTextContents()
  const numbers = prices.map((p) => Number(p.replace(/[^0-9.]/g, '')))
  expect(numbers).toEqual([...numbers].sort((a, b) => a - b))
  await page.getByText('Occasions', { exact: true }).first().click()
  await page.getByText('Housewarming', { exact: true }).click()
  await expect(page.getByText('Gifts for Housewarming')).toBeVisible()
  await page.getByText('All gifts', { exact: true }).first().click()
  await page.getByRole('button', { name: 'Show more gifts' }).click()
  await expect(page.locator('article')).toHaveCount(24)
})

test('mobile layout and long input stay within viewport', async ({ page }) => {
  for (const width of [320, 390, 768, 1024]) {
    await page.setViewportSize({ width, height: 850 })
    await page.getByLabel('Occasion', { exact: true }).fill('z'.repeat(100))
    await page.getByRole('button', { name: 'Find gifts' }).click()
    await expect(page.getByText('No matching gifts found')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    await page.getByText('Explore featured gifts').click()
  }
})

test('request failure offers retry', async ({ page }) => {
  await page.route('**/api/recommendations*', (route) => route.abort(), { times: 1 })
  await page.getByText('Diwali', { exact: true }).last().click()
  await page.getByText('Try again').click()
  await expect(page.getByText('Gifts for Diwali')).toBeVisible()
})

test('shopper sees the search mode and the terms returned by Grok', async ({ page }) => {
  await page.route('**/api/recommendations', async route => {
    expect(route.request().method()).toBe('POST')
    expect(route.request().postDataJSON().use_llm).toBe(true)
    await route.fulfill({ json: { products: [], llm_status: 'used', semantic: true,
      keywords: ['ceramics'], max_price: 800, excluded: [] } })
  })
  await page.getByRole('textbox', {name:'Occasion'}).fill('Studio opening')
  await page.getByRole('button', {name:'Find gifts'}).click()
  await expect(page.locator('.search-note')).toContainText('Grok suggested ceramics')
  await expect(page.locator('.search-note')).toContainText('800')
})

test('capture assignment screenshots', async ({ page }) => {
  test.skip(!process.env.CAPTURE, 'Set CAPTURE to refresh the images in docs.')
  async function capture(name) {
    await page.evaluate(async () => {
      await document.fonts.ready
      await Promise.all([...document.images].slice(0, 5).map((img) => img.decode()))
    })
    await page.screenshot({ path: '../docs/' + name + '.png' })
  }
  await capture('occasion-input')
  await page.getByRole('textbox').fill('Birthday')
  await page.getByRole('textbox').press('Enter')
  await expect(page.getByText('Gifts for Birthday')).toBeVisible()
  await capture('product-results')
})
