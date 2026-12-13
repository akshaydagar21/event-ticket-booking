import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { join } from "node:path";

const baseURL = "http://127.0.0.1:5173";
const shotDir = process.env.SCREENSHOT_DIR;
const futureDate = (days: number) =>
  new Date(Date.now() + days * 86400000).toISOString().slice(0, 16);

async function signIn(page: Page, email: string, password: string) {
  await page.goto(baseURL);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Explore" })).toBeVisible();
}

async function createEvent(
  page: Page,
  code: string,
  name: string,
  venue: string,
  category: string,
  days: number,
  seats: number,
  price: string,
) {
  await page.getByRole("button", { name: "Create event" }).click();
  const form = page.getByRole("dialog", { name: "Event editor" });
  await form.getByLabel("code").fill(code);
  await form.getByLabel("name").fill(name);
  await form.getByLabel("venue").fill(venue);
  await form.getByLabel("category").fill(category);
  await form.getByLabel("Date").fill(futureDate(days));
  await form.getByLabel("Price").fill(price);
  await form.getByLabel("Available seats").fill(String(seats));
  await form.getByRole("button", { name: "Save event" }).click();
  await expect(form).toBeHidden();
}

async function shot(page: Page, name: string) {
  if (shotDir)
    await page.screenshot({
      path: join(shotDir, name + ".png"),
      fullPage: true,
    });
}

async function mobilePage(context: BrowserContext) {
  const page = await context.newPage();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(baseURL);
  return page;
}

test("admin, search, booking, cancellation, and responsive UI use the real API", async ({
  browser,
  page: admin,
}) => {
  const errors: string[] = [];
  admin.on("pageerror", (error) => errors.push(error.message));
  await signIn(admin, "admin@example.test", "local-test-admin-password");
  await admin.getByRole("button", { name: "Manage events" }).click();
  await createEvent(
    admin,
    "JAZZ-1",
    "Sunset Jazz",
    "City Hall",
    "Concert",
    15,
    2,
    "499.50",
  );
  await createEvent(
    admin,
    "CONF-1",
    "Design Assembly",
    "Studio One",
    "Conference",
    20,
    0,
    "900",
  );
  await createEvent(
    admin,
    "SPORT-1",
    "Night Football",
    "Town Grounds",
    "Sports",
    25,
    12,
    "250",
  );
  await createEvent(
    admin,
    "PAST-1",
    "Yesterday Show",
    "Old Hall",
    "Theatre",
    -1,
    5,
    "100",
  );
  const jazzAdmin = admin.locator("article").filter({ hasText: "Sunset Jazz" });
  await expect(jazzAdmin).toContainText("2 seats available");
  await shot(admin, "admin-desktop");
  await jazzAdmin.getByRole("button", { name: "Edit" }).click();

  const userContext = await browser.newContext({ timezoneId: "UTC" });
  const user = await userContext.newPage();
  user.on("pageerror", (error) => errors.push(error.message));
  await user.goto(baseURL);
  await user
    .getByRole("button", { name: "New here? Create an account" })
    .click();
  await user.getByLabel("Email").fill("buyer@example.test");
  await user.getByLabel("Password").fill("local-test-buyer-password");
  await user.getByRole("button", { name: "Register", exact: true }).click();
  const jazz = user.locator("article").filter({ hasText: "Sunset Jazz" });
  await expect(jazz).toBeVisible();
  await expect(user.getByRole("button", { name: "Manage events" })).toHaveCount(
    0,
  );
  await expect(user.getByText("Yesterday Show")).toHaveCount(0);
  await expect(
    user
      .locator("article")
      .filter({ hasText: "Design Assembly" })
      .getByRole("button", { name: "Book" }),
  ).toBeDisabled();
  await shot(user, "explore-desktop");

  await user.getByLabel("Event name").fill("jazz");
  await user.getByLabel("Venue").fill("city hall");
  await user.getByLabel("Category").fill("concert");
  await user.getByLabel("Min price").fill("400");
  await user.getByLabel("Max price").fill("500");
  await user.getByLabel("From").fill(futureDate(10));
  await user.getByLabel("Until").fill(futureDate(16));
  await expect(user.locator("article")).toHaveCount(1);
  await expect(jazz).toBeVisible();
  await jazz.getByRole("button", { name: "Book" }).click();
  const dialog = user.getByRole("dialog", { name: "Book tickets" });
  await dialog.getByLabel("Tickets").fill("3");
  await expect(
    dialog.getByRole("button", { name: "Confirm booking" }),
  ).toBeDisabled();
  await dialog.getByLabel("Tickets").fill("2");
  await expect(dialog).toContainText("₹999.00");
  await shot(user, "book-tickets-desktop");
  await dialog.getByRole("button", { name: "Confirm booking" }).click();
  await expect(user.getByRole("status")).toHaveText("Booking confirmed!");
  await expect(jazz.getByRole("button", { name: "Book" })).toBeDisabled();

  // The admin opened this form when two seats were available.
  // Saving a price later must not resurrect those seats.
  const editor = admin.getByRole("dialog", { name: "Event editor" });
  await editor.getByLabel("Price").fill("650");
  await editor.getByRole("button", { name: "Save event" }).click();
  await expect(jazzAdmin).toContainText("0 seats available");
  await expect(jazzAdmin).toContainText("₹650.00");

  await user.getByRole("button", { name: "My bookings" }).click();
  const booking = user.locator("article").filter({ hasText: "Sunset Jazz" });
  await expect(booking).toContainText("2 tickets");
  await expect(booking).toContainText("₹999.00");
  await shot(user, "my-bookings-desktop");
  await booking.getByRole("button", { name: "Cancel booking" }).click();
  await expect(
    booking.getByRole("button", { name: "Cancel booking" }),
  ).toBeDisabled();
  await expect(booking.getByText("cancelled", { exact: true })).toBeVisible();

  await admin.reload();
  await admin.getByRole("button", { name: "Manage events" }).click();
  await expect(jazzAdmin).toContainText("2 seats available");
  const design = admin
    .locator("article")
    .filter({ hasText: "Design Assembly" });
  await design.getByRole("button", { name: "Add seats" }).click();
  const add = admin.getByRole("dialog", { name: "Add seats" });
  await add.getByLabel("Seats to add").fill("3");
  await add.getByRole("button", { name: "Confirm seats" }).click();
  await expect(design).toContainText("3 seats available");
  const football = admin
    .locator("article")
    .filter({ hasText: "Night Football" });
  admin.once("dialog", (dialog) => dialog.accept());
  await football.getByRole("button", { name: "Delete" }).click();
  await expect(football).toHaveCount(0);

  // sessionStorage is per tab, so log in again to verify the login flow on mobile.
  const mobile = await mobilePage(userContext);
  await signIn(mobile, "buyer@example.test", "local-test-buyer-password");
  await expect(mobile.getByText("Sunset Jazz")).toBeVisible();
  await expect(mobile.getByText("Night Football")).toHaveCount(0);
  expect(
    await mobile.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await shot(mobile, "explore-mobile");
  const mobileJazz = mobile
    .locator("article")
    .filter({ hasText: "Sunset Jazz" });
  const book = mobileJazz.getByRole("button", { name: "Book" });
  await expect(book).toBeEnabled();
  // The event begins while this already-loaded page is still open.
  await mobile.clock.setFixedTime(new Date(futureDate(16) + ":00Z"));
  await expect(book).toBeDisabled();
  await mobile.getByRole("button", { name: "Sign out" }).click();
  await expect(
    mobile.getByRole("heading", { name: "Welcome back." }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
