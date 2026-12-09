const IST_ZONE = 'Asia/Kolkata';

/** Convert a UTC/API timestamp to the wall-clock value expected by datetime-local, in IST. */
export function toDatetimeLocalIST(iso: string | null | undefined): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: IST_ZONE,
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(date);
  const part = (type: string) => parts.find((item) => item.type === type)?.value || '';
  return `${part('year')}-${part('month')}-${part('day')}T${part('hour')}:${part('minute')}`;
}

/** Convert a datetime-local wall-clock value entered as IST into an unambiguous UTC ISO timestamp. */
export function fromDatetimeLocalIST(value: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value);
  if (!match) throw new Error('Enter a valid date and time.');
  const [, year, month, day, hour, minute] = match;
  // India has a fixed UTC+05:30 offset and does not observe daylight saving time.
  return new Date(Date.UTC(+year, +month - 1, +day, +hour, +minute) - 330 * 60_000).toISOString();
}

export function formatISTDateTime(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return (
    d.toLocaleString('en-IN', {
      timeZone: IST_ZONE,
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    }) + ' IST'
  );
}

export function formatISTDate(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-IN', {
    timeZone: IST_ZONE,
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function formatMeetingTimeIST(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;

  const fmtDay = (dt: Date) =>
    dt.toLocaleDateString('en-CA', { timeZone: IST_ZONE });
  const now = new Date();
  const tomorrow = new Date(now.getTime() + 86400000);

  const timeStr = d.toLocaleTimeString('en-IN', {
    timeZone: IST_ZONE,
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  });

  if (fmtDay(d) === fmtDay(now)) return `Today · ${timeStr} IST`;
  if (fmtDay(d) === fmtDay(tomorrow)) return `Tomorrow · ${timeStr} IST`;

  const dateStr = d.toLocaleDateString('en-IN', {
    timeZone: IST_ZONE,
    month: 'short',
    day: 'numeric',
  });
  return `${dateStr} · ${timeStr} IST`;
}
