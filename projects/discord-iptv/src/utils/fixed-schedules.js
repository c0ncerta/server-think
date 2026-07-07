const fs = require('node:fs');

const { readJsonFileSync } = require('./persistent-json');
const { formatDateForApi, getTimeZoneParts } = require('./time');

const DAY_NAME_TO_INDEX = {
  sunday: 0,
  domingo: 0,
  monday: 1,
  lunes: 1,
  tuesday: 2,
  martes: 2,
  wednesday: 3,
  miercoles: 3,
  miércoles: 3,
  thursday: 4,
  jueves: 4,
  friday: 5,
  viernes: 5,
  saturday: 6,
  sabado: 6,
  sábado: 6
};

function normalizeDayOfWeek(dayOfWeek) {
  const key = String(dayOfWeek || '')
    .trim()
    .toLowerCase();
  return Object.prototype.hasOwnProperty.call(DAY_NAME_TO_INDEX, key) ? DAY_NAME_TO_INDEX[key] : null;
}

function getLocalWeekdayIndex(date, timeZone) {
  const weekday = new Intl.DateTimeFormat('en-US', {
    timeZone,
    weekday: 'long'
  })
    .format(date)
    .trim()
    .toLowerCase();

  return DAY_NAME_TO_INDEX[weekday] ?? null;
}

function resolveUtcDateForLocalSchedule(localDate, time, timeZone) {
  const [year, month, day] = String(localDate)
    .split('-')
    .map((value) => Number.parseInt(value, 10));
  const [hour, minute] = String(time)
    .split(':')
    .map((value) => Number.parseInt(value, 10));

  if (![year, month, day, hour, minute].every(Number.isInteger)) {
    throw new Error(`No se pudo resolver la fecha/hora local ${localDate} ${time} (${timeZone}).`);
  }

  const approximateUtc = new Date(Date.UTC(year, month - 1, day, hour, minute));

  for (let offsetMinutes = -18 * 60; offsetMinutes <= 18 * 60; offsetMinutes += 1) {
    const candidate = new Date(approximateUtc.getTime() + offsetMinutes * 60 * 1000);
    const parts = getTimeZoneParts(candidate, timeZone);

    if (
      Number(parts.year) === year &&
      Number(parts.month) === month &&
      Number(parts.day) === day &&
      Number(parts.hour) === hour &&
      Number(parts.minute) === minute
    ) {
      return candidate.toISOString();
    }
  }

  throw new Error(`No se pudo convertir ${localDate} ${time} (${timeZone}) a UTC.`);
}

function normalizeFixedScheduleEntry(entry, configTimeZone) {
  if (!entry || typeof entry !== 'object') {
    return null;
  }

  const id = entry.id ? String(entry.id).trim() : null;
  const title = entry.title ? String(entry.title).trim() : null;
  const dayOfWeek = normalizeDayOfWeek(entry.dayOfWeek);
  const time = entry.time ? String(entry.time).trim() : null;
  const timeZone = entry.timeZone ? String(entry.timeZone).trim() : configTimeZone;
  const streamIds = Array.isArray(entry.streamIds)
    ? entry.streamIds.map((value) => String(value).trim()).filter(Boolean)
    : [];

  if (!id || !title || dayOfWeek === null || !time || streamIds.length === 0) {
    return null;
  }

  return {
    id,
    title,
    displayTitle: entry.displayTitle ? String(entry.displayTitle).trim() : title,
    dayOfWeek,
    time,
    timeZone,
    streamIds,
    preferredSlot: entry.preferredSlot === 'secondary' ? 'secondary' : 'primary',
    enabled: entry.enabled !== false,
    category: entry.category ? String(entry.category).trim() : 'Programas',
    channelName: entry.channelName ? String(entry.channelName).trim() : title,
    broadcasterName: entry.broadcasterName ? String(entry.broadcasterName).trim() : null
  };
}

function loadFixedSchedules(config, fsModule = fs) {
  if (!config?.fixedSchedulesPath) {
    return [];
  }

  const payload = readJsonFileSync(config.fixedSchedulesPath, { events: [] }, fsModule);
  const entries = Array.isArray(payload)
    ? payload
    : Array.isArray(payload?.events)
      ? payload.events
      : [];

  return entries
    .map((entry) => normalizeFixedScheduleEntry(entry, config.timeZone))
    .filter((entry) => entry && entry.enabled);
}

function buildTodayFixedEvents(config, { now = new Date(), fsModule = fs } = {}) {
  const entries = loadFixedSchedules(config, fsModule);

  return entries
    .filter((entry) => getLocalWeekdayIndex(now, entry.timeZone) === entry.dayOfWeek)
    .map((entry) => {
      const localDate = formatDateForApi(now, entry.timeZone);
      const utcDate = resolveUtcDateForLocalSchedule(localDate, entry.time, entry.timeZone);

      return {
        id: `${entry.id}:${localDate}`,
        kind: 'fixed_program',
        title: entry.displayTitle,
        utcDate,
        competition: entry.category,
        category: entry.category,
        status: 'SCHEDULED',
        preferredSlot: entry.preferredSlot,
        channelName: entry.channelName,
        broadcasters: entry.broadcasterName ? [{ name: entry.broadcasterName, countryCode: 'ES' }] : [],
        streamCandidates: entry.streamIds.map((streamId, index) => ({
          streamId,
          label:
            index === 0
              ? entry.broadcasterName || entry.displayTitle
              : `${entry.broadcasterName || entry.displayTitle} backup ${index + 1}`,
          quality: index === 0 ? 'main' : 'backup',
          priority: index + 1
        }))
      };
    })
    .sort((left, right) => new Date(left.utcDate).getTime() - new Date(right.utcDate).getTime());
}

module.exports = {
  buildTodayFixedEvents,
  loadFixedSchedules,
  normalizeDayOfWeek,
  resolveUtcDateForLocalSchedule
};
