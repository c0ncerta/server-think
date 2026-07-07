export function getLocalDayRange(dayOffset = 0): { from: string; to: string } {
  const now = new Date();
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate() + dayOffset);
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate() + dayOffset + 1);

  return {
    from: start.toISOString(),
    to: end.toISOString(),
  };
}

function parseDateInputParts(dateInput: string): [number, number, number] | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateInput.trim());
  if (!match) {
    return null;
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (!Number.isInteger(year) || !Number.isInteger(month) || !Number.isInteger(day)) {
    return null;
  }

  return [year, month, day];
}

function buildUtcDate(
  year: number,
  month: number,
  day: number,
  hours: number,
  minutes: number,
  seconds: number,
): Date | null {
  const date = new Date(Date.UTC(year, month - 1, day, hours, minutes, seconds));
  if (
    date.getUTCFullYear() !== year ||
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day
  ) {
    return null;
  }

  return date;
}

export function parseDateInputToUtcStart(dateInput: string): string | null {
  const parts = parseDateInputParts(dateInput);
  if (!parts) {
    return null;
  }

  const [year, month, day] = parts;
  return buildUtcDate(year, month, day, 0, 0, 0)?.toISOString() ?? null;
}

export function parseDateInputToUtcEnd(dateInput: string): string | null {
  const parts = parseDateInputParts(dateInput);
  if (!parts) {
    return null;
  }

  const [year, month, day] = parts;
  return buildUtcDate(year, month, day, 23, 59, 59)?.toISOString() ?? null;
}
