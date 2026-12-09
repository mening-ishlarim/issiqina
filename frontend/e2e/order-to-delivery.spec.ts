import { expect, test } from '@playwright/test';

const API_BASE = process.env.VITE_API_BASE_URL || 'http://localhost:8000';

test('end-to-end order to delivery flow across customer, owner and courier', async ({
  browser,
}) => {
  const customerContext = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const ownerContext = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const courierContext = await browser.newContext({ viewport: { width: 390, height: 844 } });

  const customerPage = await customerContext.newPage();
  const ownerPage = await ownerContext.newPage();
  const courierPage = await courierContext.newPage();

  // 1. Customer logs in via UI
  await customerPage.goto('/login');
  await customerPage.getByLabel(/Email/i).fill('e2e_customer@example.com');
  await customerPage.getByLabel(/Parol/i).fill('StrongPassword123!');
  await customerPage.getByRole('main').getByRole('button', { name: /Kirish/i }).click();
  await expect(customerPage).toHaveURL(/\/$/);

  // 2. Customer selects restaurant and adds dish to cart
  await customerPage.getByText('E2E Tandir').first().click();
  await expect(customerPage.getByText('E2E Osh')).toBeVisible();
  await customerPage.getByRole('button', { name: /Savatchaga qo'shish/i }).first().click();
  await customerPage.goto('/checkout');

  // 3. Customer fills delivery form and creates order
  await customerPage.getByLabel(/Yetkazib berish manzili/i).fill('Toshkent, Amir Temur 10');
  await customerPage.getByLabel(/Telefon raqami/i).fill('+998901112233');
  await customerPage.getByRole('button', { name: /Buyurtma yaratish/i }).click();

  // Server delivery fee is displayed before demo card payment
  await expect(customerPage.getByText(/Yetkazib berish haqi/i)).toBeVisible();
  await customerPage.getByLabel(/Karta raqami/i).fill('8600 1234 5678 9012');
  await expect(customerPage.getByLabel(/CVV/i)).toHaveCount(0);
  await customerPage.getByRole('button', { name: /To'lash/i }).click();

  await expect(customerPage).toHaveURL(/\/orders\/\d+/);
  const orderId = customerPage.url().split('/').filter(Boolean).pop();
  expect(orderId).toBeTruthy();

  // 4. Owner logs in, confirms and marks order as preparing
  await ownerPage.goto('/login');
  await ownerPage.getByLabel(/Email/i).fill('e2e_owner@example.com');
  await ownerPage.getByLabel(/Parol/i).fill('StrongPassword123!');
  await ownerPage.getByRole('main').getByRole('button', { name: /Kirish/i }).click();
  await expect(ownerPage).toHaveURL(/\/$/);
  await ownerPage.goto('/owner');
  await ownerPage.getByRole('link', { name: /Boshqarish/i }).first().click();

  const confirmBtn = ownerPage.getByRole('button', { name: /Tasdiqlash/i }).first();
  await expect(confirmBtn).toBeVisible();
  await confirmBtn.click();

  const prepBtn = ownerPage.getByRole('button', { name: /Tayyorlashni boshlash/i }).first();
  await expect(prepBtn).toBeVisible();
  await prepBtn.click();

  // 5. Courier logs in, picks up (now enabled!) and marks delivered
  await courierPage.goto('/login');
  await courierPage.getByLabel(/Email/i).fill('e2e_courier@example.com');
  await courierPage.getByLabel(/Parol/i).fill('StrongPassword123!');
  await courierPage.getByRole('main').getByRole('button', { name: /Kirish/i }).click();
  await expect(courierPage).toHaveURL(/\/$/);
  await courierPage.goto('/courier');

  // If order was waiting before pickup, active delivery should already be reserved for courier
  const pickupBtn = courierPage.getByRole('button', { name: /Zakazni oldim/i });
  await expect(pickupBtn).toBeEnabled({ timeout: 15_000 });
  await pickupBtn.click();

  const deliveredBtn = courierPage.getByRole('button', { name: /Yetkazib berdim/i });
  await expect(deliveredBtn).toBeVisible({ timeout: 15_000 });
  await deliveredBtn.click();

  // 6. Customer sees delivered status (live WS or reload check)
  await customerPage.reload();
  await expect(customerPage.getByText(/Yetkazib berildi/i).first()).toBeVisible({
    timeout: 15_000,
  });

  // Verify backend health remained OK
  const health = await customerPage.request.get(`${API_BASE}/api/health/`);
  expect(health.ok()).toBe(true);

  await customerContext.close();
  await ownerContext.close();
  await courierContext.close();
});
