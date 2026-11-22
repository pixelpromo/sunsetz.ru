const API = "https://api.telegram.org";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/") {
      return new Response("Catch The Sun is running", { status: 200 });
    }
    if (request.method !== "POST" || url.pathname !== "/telegram") {
      return new Response("Not found", { status: 404 });
    }
    const secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token");
    if (!env.WEBHOOK_SECRET || secret !== env.WEBHOOK_SECRET) {
      return new Response("Unauthorized", { status: 401 });
    }
    try {
      const update = await request.json();
      await handleUpdate(update, env);
      return new Response("OK");
    } catch (error) {
      console.error("Update failed", error);
      return new Response("Internal error", { status: 500 });
    }
  },
  async scheduled(controller, env, ctx) {
    ctx.waitUntil(runReminders(env));
  },
};

async function telegram(env, method, payload) {
  const response = await fetch(`${API}/bot${env.BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok || !data.ok) throw new Error(`Telegram ${method}: ${JSON.stringify(data)}`);
  return data.result;
}

async function send(env, chatId, text, extra = {}) {
  return telegram(env, "sendMessage", {
    chat_id: chatId, text, parse_mode: "HTML", ...extra,
  });
}

function keyboard() {
  return {
    keyboard: [
      [{ text: "📍 Место" }],
      [{ text: "🌅 Сегодня" }, { text: "🌇 Завтра" }],
      [{ text: "🔔 Напоминания" }],
    ],
    resize_keyboard: true,
  };
}

async function ensureUser(env, id, language = "ru") {
  await env.DB.prepare(
    "INSERT OR IGNORE INTO users (telegram_id, language, reminder_minutes, sunrise_enabled, sunset_enabled, created_at) VALUES (?, ?, 30, 1, 1, ?)"
  ).bind(id, language, Date.now()).run();
}

async function handleUpdate(update, env) {
  if (update.callback_query) return handleCallback(update.callback_query, env);
  const message = update.message;
  if (!message?.from) return;
  const id = message.from.id;
  const language = (message.from.language_code || "ru").startsWith("ru") ? "ru" : "en";
  await ensureUser(env, id, language);

  if (message.location) {
    const { latitude, longitude } = message.location;
    const meta = await timezoneFor(latitude, longitude);
    const name = `${latitude.toFixed(4)}, ${longitude.toFixed(4)}`;
    await saveLocation(env, id, name, latitude, longitude, meta.timezone);
    return send(env, id, `Место сохранено: <b>${name}</b>\nЧасовой пояс: ${meta.timezone}`, { reply_markup: keyboard() });
  }

  const text = (message.text || "").trim();
  if (text === "/start") {
    await send(env, id, "Привет! Я Catch The Sun 🌅\nПокажу время рассвета и заката и напомню за 30 минут.", { reply_markup: keyboard() });
  } else if (text === "📍 Место" || text === "/location") {
    await send(env, id, "Отправь геолокацию кнопкой ниже или напиши название города.", {
      reply_markup: { keyboard: [[{ text: "📍 Отправить геолокацию", request_location: true }], [{ text: "Отмена" }]], resize_keyboard: true, one_time_keyboard: true },
    });
  } else if (text === "🌅 Сегодня" || text === "🌇 Завтра" || text === "/today" || text === "/tomorrow") {
    return showForecast(env, id, text === "🌇 Завтра" || text === "/tomorrow" ? 1 : 0);
  } else if (text === "🔔 Напоминания" || text === "/reminders") {
    const user = await env.DB.prepare("SELECT sunrise_enabled, sunset_enabled, reminder_minutes FROM users WHERE telegram_id=?").bind(id).first();
    await send(env, id, `Напоминания за ${user?.reminder_minutes ?? 30} минут.\nРассвет: ${user?.sunrise_enabled ? "включён" : "выключен"}\nЗакат: ${user?.sunset_enabled ? "включён" : "выключен"}\n\nКоманды: /sunrise_on, /sunrise_off, /sunset_on, /sunset_off`, { reply_markup: keyboard() });
  } else if (["/sunrise_on","/sunrise_off","/sunset_on","/sunset_off"].includes(text)) {
    const field = text.includes("sunrise") ? "sunrise_enabled" : "sunset_enabled";
    const value = text.endsWith("_on") ? 1 : 0;
    await env.DB.prepare(`UPDATE users SET ${field}=? WHERE telegram_id=?`).bind(value, id).run();
    await send(env, id, "Настройки напоминаний сохранены.", { reply_markup: keyboard() });
  } else if (text === "Отмена") {
    await send(env, id, "Хорошо.", { reply_markup: keyboard() });
  } else if (text && !text.startsWith("/")) {
    return searchCity(env, id, text);
  }
}

async function searchCity(env, id, term) {
  if (term.length < 2) return send(env, id, "Введи хотя бы 2 символа.");
  const url = new URL("https://geocoding-api.open-meteo.com/v1/search");
  url.search = new URLSearchParams({ name: term, count: "6", language: "en", format: "json" });
  const response = await fetch(url);
  if (!response.ok) return send(env, id, "Не удалось найти город. Попробуй ещё раз.");
  const data = await response.json();
  const results = (data.results || []).filter(x => x.timezone);
  if (!results.length) return send(env, id, "Город не найден. Попробуй другое название или отправь геолокацию.");
  const buttons = results.map(city => [{
    text: `${city.name}, ${city.country_code || ""}`.slice(0, 60),
    callback_data: `city:${city.id}`,
  }]);
  await env.DB.prepare("DELETE FROM city_searches WHERE telegram_id=?").bind(id).run();
  for (const city of results) {
    await env.DB.prepare("INSERT OR REPLACE INTO city_searches (telegram_id, city_id, name, country_code, latitude, longitude, timezone) VALUES (?, ?, ?, ?, ?, ?, ?)")
      .bind(id, city.id, city.name, city.country_code || "", city.latitude, city.longitude, city.timezone).run();
  }
  return send(env, id, "Выбери подходящий город:", { reply_markup: { inline_keyboard: buttons } });
}

async function handleCallback(query, env) {
  const id = query.from.id;
  const data = query.data || "";
  if (data.startsWith("city:")) {
    const cityId = Number(data.slice(5));
    const city = await env.DB.prepare("SELECT * FROM city_searches WHERE telegram_id=? AND city_id=?").bind(id, cityId).first();
    if (city) {
      await saveLocation(env, id, city.name, city.latitude, city.longitude, city.timezone, city.country_code);
      await telegram(env, "sendMessage", { chat_id: id, text: `Место сохранено: <b>${city.name}, ${city.country_code}</b>\nЧасовой пояс: ${city.timezone}`, parse_mode: "HTML", reply_markup: keyboard() });
    }
  }
  await telegram(env, "answerCallbackQuery", { callback_query_id: query.id });
}

async function timezoneFor(latitude, longitude) {
  const url = new URL("https://api.open-meteo.com/v1/forecast");
  url.search = new URLSearchParams({ latitude: String(latitude), longitude: String(longitude), current: "temperature_2m", timezone: "auto" });
  const response = await fetch(url);
  if (!response.ok) throw new Error("Timezone lookup failed");
  const data = await response.json();
  return { timezone: data.timezone || "UTC" };
}

async function saveLocation(env, id, name, latitude, longitude, timezone, countryCode = "") {
  await env.DB.prepare("INSERT INTO locations (telegram_id, name, latitude, longitude, timezone, country_code) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(telegram_id) DO UPDATE SET name=excluded.name, latitude=excluded.latitude, longitude=excluded.longitude, timezone=excluded.timezone, country_code=excluded.country_code")
    .bind(id, name, latitude, longitude, timezone, countryCode).run();
  await env.DB.prepare("DELETE FROM daily_sun WHERE telegram_id=?").bind(id).run();
}

function localDate(date, timezone) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
}
function localTime(iso, timezone) {
  return new Intl.DateTimeFormat("ru-RU", { timeZone: timezone, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(iso));
}
function shiftDate(dateText, days) {
  const d = new Date(dateText + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

async function getSun(env, location, date) {
  let row = await env.DB.prepare("SELECT sunrise, sunset FROM daily_sun WHERE telegram_id=? AND local_date=?").bind(location.telegram_id, date).first();
  if (row) return row;
  const url = new URL("https://api.sunrise-sunset.org/json");
  url.search = new URLSearchParams({ lat: String(location.latitude), lng: String(location.longitude), date, formatted: "0" });
  const response = await fetch(url);
  if (!response.ok) throw new Error("Sun times lookup failed");
  const payload = await response.json();
  if (payload.status !== "OK") throw new Error("Sun times unavailable");
  const sunrise = payload.results.sunrise;
  const sunset = payload.results.sunset;
  await env.DB.prepare("INSERT OR REPLACE INTO daily_sun (telegram_id, local_date, sunrise, sunset) VALUES (?, ?, ?, ?)")
    .bind(location.telegram_id, date, sunrise, sunset).run();
  return { sunrise, sunset };
}

async function showForecast(env, id, dayOffset) {
  const location = await env.DB.prepare("SELECT * FROM locations WHERE telegram_id=?").bind(id).first();
  if (!location) return send(env, id, "Сначала выбери место: нажми «📍 Место».", { reply_markup: keyboard() });
  const today = localDate(new Date(), location.timezone);
  const date = shiftDate(today, dayOffset);
  const sun = await getSun(env, location, date);
  await send(env, id, `📍 <b>${location.name}</b>\n${dayOffset ? "Завтра" : "Сегодня"}, ${date.split("-").reverse().join(".")}\n🌅 Рассвет: <b>${localTime(sun.sunrise, location.timezone)}</b>\n🌇 Закат: <b>${localTime(sun.sunset, location.timezone)}</b>`, { reply_markup: keyboard() });
}

async function runReminders(env) {
  const now = new Date();
  const users = await env.DB.prepare("SELECT u.telegram_id, u.reminder_minutes, u.sunrise_enabled, u.sunset_enabled, l.name, l.latitude, l.longitude, l.timezone FROM users u JOIN locations l ON l.telegram_id=u.telegram_id").all();
  for (const user of users.results || []) {
    try {
      const date = localDate(now, user.timezone);
      const sun = await getSun(env, { ...user, telegram_id: user.telegram_id }, date);
      for (const eventType of ["sunrise", "sunset"]) {
        if (!user[eventType + "_enabled"]) continue;
        const eventIso = sun[eventType];
        const dueAt = new Date(new Date(eventIso).getTime() - user.reminder_minutes * 60000);
        const age = now.getTime() - dueAt.getTime();
        if (age < 0 || age >= 120000) continue;
        const key = `${user.telegram_id}:${date}:${eventType}`;
        const claimed = await env.DB.prepare("INSERT OR IGNORE INTO sent_reminders (reminder_key, sent_at) VALUES (?, ?)")
          .bind(key, now.toISOString()).run();
        if (claimed.meta.changes) {
          try {
            await send(env, user.telegram_id, eventType === "sunrise"
              ? `🌅 Скоро рассвет в ${user.name}! Солнце взойдёт в ${localTime(eventIso, user.timezone)}.`
              : `🌇 Скоро закат в ${user.name}! Солнце зайдёт в ${localTime(eventIso, user.timezone)}.`);
          } catch (e) {
            await env.DB.prepare("DELETE FROM sent_reminders WHERE reminder_key=?").bind(key).run();
            throw e;
          }
        }
      }
    } catch (error) {
      console.error("Reminder failed for user", user.telegram_id, error);
    }
  }
}
