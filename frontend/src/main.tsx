import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
type Session = { token: string; role: string; email: string };
type EventItem = {
  id: number;
  code: string;
  name: string;
  venue: string;
  category: string;
  date: string;
  price: number;
  seats: number;
};
type Booking = {
  id: number;
  name: string;
  venue: string;
  date: string;
  tickets: number;
  totalPrice: number;
  status: string;
};
const money = (n: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(
    n,
  );
const date = (s: string) =>
  new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(s));
const local = (s: string) => {
  const d = new Date(s);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
};
function App() {
  const [session, setSession] = useState<Session | null>(() => {
    try {
      return JSON.parse(sessionStorage.getItem("session") || "null");
    } catch {
      return null;
    }
  });
  const [register, setRegister] = useState(false);
  const [page, setPage] = useState<"events" | "bookings" | "admin">("events");
  const [events, setEvents] = useState<EventItem[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<EventItem | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [editing, setEditing] = useState<EventItem | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [seatEvent, setSeatEvent] = useState<EventItem | null>(null);
  const latestLoad = useRef(0);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!session) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 1_000);
    return () => window.clearInterval(timer);
  }, [session]);
  async function api(path: string, method = "GET", body?: unknown) {
    const r = await fetch("/api" + path, {
      method,
      headers: {
        "Content-Type": "application/json",
        ...(session ? { Authorization: "Bearer " + session.token } : {}),
      },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    if (r.status === 204) return null;
    const data = await r.json();
    if (!r.ok)
      throw Error(
        typeof data.detail === "string"
          ? data.detail
          : Array.isArray(data.detail)
            ? data.detail.map((issue: { msg: string }) => issue.msg).join("; ")
            : "Request failed",
      );
    return data;
  }
  async function load() {
    const request = ++latestLoad.current;
    if (!session) return;
    try {
      if (page === "bookings") {
        const data = await api("/bookings/me");
        if (request === latestLoad.current) setBookings(data);
      } else {
        const params = new URLSearchParams();
        Object.entries(filters).forEach(([k, v]) => {
          if (v)
            params.set(k, k.endsWith("Date") ? new Date(v).toISOString() : v);
        });
        const data = await api("/events/search?" + params);
        if (request === latestLoad.current) setEvents(data);
      }
    } catch (e) {
      if (request === latestLoad.current) setError((e as Error).message);
    }
  }
  useEffect(() => {
    setError("");
    void load();
    return () => {
      latestLoad.current++;
    };
  }, [session, page, filters]);
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function logout() {
    setSession(null);
    sessionStorage.removeItem("session");
    setPage("events");
    setEvents([]);
    setBookings([]);
    setFilters({});
    setSelected(null);
    setFormOpen(false);
    setSeatEvent(null);
    setError("");
    setNotice("");
  }
  return (
    <>
      <header>
        <a className="brand" href="#" onClick={() => setPage("events")}>
          out<span>there.</span>
        </a>
        {session && (
          <nav>
            <button onClick={() => setPage("events")}>Explore</button>
            <button onClick={() => setPage("bookings")}>My bookings</button>
            {session.role === "admin" && (
              <button onClick={() => setPage("admin")}>Manage events</button>
            )}
            <button onClick={logout}>Sign out</button>
          </nav>
        )}
      </header>
      <main>
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
        {notice && (
          <div role="status" className="notice">
            {notice}
          </div>
        )}
        {!session ? (
          <section className="auth panel">
            <p className="eyebrow">YOUR NEXT EXPERIENCE</p>
            <h1>{register ? "Create an account" : "Welcome back."}</h1>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                run(async () => {
                  const s = await api(
                    "/auth/" + (register ? "register" : "login"),
                    "POST",
                    Object.fromEntries(f),
                  );
                  sessionStorage.setItem("session", JSON.stringify(s));
                  setSession(s);
                });
              }}
            >
              <label>
                Email
                <input name="email" type="email" required />
              </label>
              <label>
                Password
                <input
                  name="password"
                  type="password"
                  minLength={register ? 8 : 1}
                  autoComplete={register ? "new-password" : "current-password"}
                  required
                />
              </label>
              <button className="primary" disabled={busy}>
                {register ? "Register" : "Sign in"}
              </button>
            </form>
            <button
              onClick={() => {
                setRegister(!register);
                setError("");
              }}
            >
              {register
                ? "Already registered? Sign in"
                : "New here? Create an account"}
            </button>
          </section>
        ) : page === "bookings" ? (
          <>
            <h1>My bookings</h1>
            <div className="grid gap-4">
              {bookings.length === 0 && <p>No bookings yet.</p>}
              {bookings.map((b) => (
                <article className="panel" key={b.id}>
                  <p className="eyebrow">{b.status}</p>
                  <h2>{b.name}</h2>
                  <p>
                    {date(b.date)} · {b.venue}
                  </p>
                  <p>
                    {b.tickets} tickets · {money(b.totalPrice)}
                  </p>
                  <button
                    disabled={
                      busy ||
                      b.status !== "confirmed" ||
                      Date.parse(b.date) <= now
                    }
                    onClick={() =>
                      run(async () => {
                        await api("/bookings/" + b.id + "/cancel", "POST");
                        setNotice("Booking cancelled");
                        await load();
                      })
                    }
                  >
                    Cancel booking
                  </button>
                </article>
              ))}
            </div>
          </>
        ) : (
          <>
            <section className="hero">
              <p className="eyebrow">MAKE TIME FOR SOMETHING GOOD</p>
              <h1>
                {page === "admin"
                  ? "Manage events"
                  : "Go somewhere. Feel something."}
              </h1>
              <p>Discover your next live experience.</p>
              {page === "admin" && (
                <button
                  className="primary"
                  onClick={() => {
                    setEditing(null);
                    setFormOpen(true);
                  }}
                >
                  Create event
                </button>
              )}
            </section>
            <section className="filters">
              {[
                ["name", "Event name", "text"],
                ["venue", "Venue", "text"],
                ["category", "Category", "text"],
                ["startDate", "From", "datetime-local"],
                ["endDate", "Until", "datetime-local"],
                ["minPrice", "Min price", "number"],
                ["maxPrice", "Max price", "number"],
              ].map(([k, l, t]) => (
                <label key={k}>
                  {l}
                  <input
                    type={t}
                    value={filters[k] || ""}
                    onChange={(e) =>
                      setFilters({ ...filters, [k]: e.target.value })
                    }
                  />
                </label>
              ))}
              <button onClick={() => setFilters({})}>Clear filters</button>
            </section>
            <div className="cards">
              {events.length === 0 && (
                <p>No upcoming events match your search.</p>
              )}
              {events.map((v, i) => (
                <article className="panel event" key={v.id}>
                  <div className={"poster poster" + (i % 3)}>
                    <span>{v.category}</span>
                    <strong>{v.name.slice(0, 1).toUpperCase()}</strong>
                  </div>
                  <div className="details">
                    <p className="eyebrow">{date(v.date)}</p>
                    <h2>{v.name}</h2>
                    <p>
                      {v.venue} · {v.code}
                    </p>
                    <p>{v.seats} seats available</p>
                    <div className="flex justify-between items-center gap-2">
                      <strong>{money(v.price)}</strong>
                      {page === "admin" ? (
                        <div className="flex flex-wrap gap-2">
                          <button
                            onClick={() => {
                              setEditing(v);
                              setFormOpen(true);
                            }}
                          >
                            Edit
                          </button>
                          <button
                            onClick={() => {
                              setError("");
                              setSeatEvent(v);
                            }}
                          >
                            Add seats
                          </button>
                          <button
                            onClick={() => {
                              if (confirm("Delete this event?"))
                                run(async () => {
                                  await api("/events/" + v.id, "DELETE");
                                  await load();
                                });
                            }}
                          >
                            Delete
                          </button>
                        </div>
                      ) : (
                        <button
                          className="primary"
                          disabled={!v.seats || Date.parse(v.date) <= now}
                          onClick={() => {
                            setSelected(v);
                            setQuantity(1);
                          }}
                        >
                          Book
                        </button>
                      )}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </>
        )}
        {selected && (
          <div className="overlay">
            <section
              className="panel modal"
              role="dialog"
              aria-modal="true"
              aria-label="Book tickets"
            >
              <h2>{selected.name}</h2>
              {error && (
                <p role="alert" className="error">
                  {error}
                </p>
              )}
              <label>
                Tickets
                <input
                  type="number"
                  min="1"
                  max={selected.seats}
                  value={quantity}
                  onChange={(e) => setQuantity(Number(e.target.value))}
                />
              </label>
              <p>Total: {money(selected.price * quantity)}</p>
              <button
                className="primary"
                disabled={
                  busy ||
                  !Number.isInteger(quantity) ||
                  quantity < 1 ||
                  quantity > selected.seats
                }
                onClick={() =>
                  run(async () => {
                    await api("/events/" + selected.id + "/book", "POST", {
                      tickets: quantity,
                    });
                    setSelected(null);
                    setNotice("Booking confirmed!");
                    await load();
                  })
                }
              >
                Confirm booking
              </button>
              <button onClick={() => setSelected(null)}>Close</button>
            </section>
          </div>
        )}
        {seatEvent && (
          <div className="overlay">
            <section
              className="panel modal"
              role="dialog"
              aria-modal="true"
              aria-label="Add seats"
            >
              <h2>Add seats to {seatEvent.name}</h2>
              {error && (
                <p role="alert" className="error">
                  {error}
                </p>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const seats = Number(
                    new FormData(e.currentTarget).get("seats"),
                  );
                  run(async () => {
                    await api(
                      "/events/" + seatEvent.id + "/add-seats",
                      "POST",
                      { seats },
                    );
                    setSeatEvent(null);
                    setNotice("Seats added");
                    await load();
                  });
                }}
              >
                <label>
                  Seats to add
                  <input
                    name="seats"
                    type="number"
                    min="1"
                    step="1"
                    autoFocus
                    required
                  />
                </label>
                <button className="primary" disabled={busy}>
                  Confirm seats
                </button>
              </form>
              <button onClick={() => setSeatEvent(null)}>Close</button>
            </section>
          </div>
        )}
        {formOpen && (
          <div className="overlay">
            <section
              className="panel modal"
              role="dialog"
              aria-modal="true"
              aria-label="Event editor"
            >
              <h2>{editing ? "Edit event" : "New event"}</h2>
              {error && (
                <p role="alert" className="error">
                  {error}
                </p>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = Object.fromEntries(new FormData(e.currentTarget));
                  run(async () => {
                    await api(
                      "/events" + (editing ? "/" + editing.id : ""),
                      editing ? "PUT" : "POST",
                      {
                        ...f,
                        date: new Date(String(f.date)).toISOString(),
                        price: Number(f.price),
                        ...(!editing ? { seats: Number(f.seats) } : {}),
                      },
                    );
                    setFormOpen(false);
                    await load();
                  });
                }}
              >
                {["code", "name", "venue", "category"].map((k) => (
                  <label key={k}>
                    {k}
                    <input
                      name={k}
                      defaultValue={editing?.[k as keyof EventItem]}
                      required
                    />
                  </label>
                ))}
                <label>
                  Date
                  <input
                    name="date"
                    type="datetime-local"
                    defaultValue={editing ? local(editing.date) : ""}
                    required
                  />
                </label>
                <label>
                  Price
                  <input
                    name="price"
                    type="number"
                    min="0"
                    step="0.01"
                    defaultValue={editing?.price}
                    required
                  />
                </label>
                {!editing && (
                  <label>
                    Available seats
                    <input
                      name="seats"
                      type="number"
                      min="0"
                      step="1"
                      required
                    />
                  </label>
                )}
                <button className="primary" disabled={busy}>
                  Save event
                </button>
              </form>
              <button onClick={() => setFormOpen(false)}>Close</button>
            </section>
          </div>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
