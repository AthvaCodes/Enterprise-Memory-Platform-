import React, { useEffect, useRef, useState } from 'react';
import { Bell, CalendarClock, Check, X } from 'lucide-react';
import { api } from '../api';
import { formatISTDateTime } from '../utils/time';

interface Notice {
  id: number;
  meeting_id: number;
  title: string;
  body: string;
  scheduled_at: string | null;
  read_at: string | null;
}

function playReminderSound() {
  try {
    const AudioContextClass = window.AudioContext || (window as any).webkitAudioContext;
    if (!AudioContextClass) return;
    const context = new AudioContextClass();
    [0, 0.22].forEach((delay, index) => {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = 'sine';
      oscillator.frequency.value = index === 0 ? 740 : 980;
      gain.gain.setValueAtTime(0.0001, context.currentTime + delay);
      gain.gain.exponentialRampToValueAtTime(0.16, context.currentTime + delay + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + delay + 0.18);
      oscillator.connect(gain);
      gain.connect(context.destination);
      oscillator.start(context.currentTime + delay);
      oscillator.stop(context.currentTime + delay + 0.2);
    });
    window.setTimeout(() => void context.close(), 800);
  } catch {
    // The visual reminder remains available if browser audio is unavailable.
  }
}

export const NotificationCenter: React.FC<{
  onOpenMeeting: (id: number) => void;
}> = ({ onOpenMeeting }) => {
  const [notices, setNotices] = useState<Notice[]>([]);
  const [open, setOpen] = useState(false);
  const [toast, setToast] = useState<Notice | null>(null);
  const knownIds = useRef(new Set<number>());

  useEffect(() => {
    let initial = true;
    const refresh = async () => {
      try {
        const items: Notice[] = await api.listNotifications();
        const newNotices = items.filter((item) => !knownIds.current.has(item.id));
        items.forEach((item) => knownIds.current.add(item.id));
        setNotices(items);
        const upcoming = newNotices.find((item) => item.scheduled_at && new Date(item.scheduled_at).getTime() > Date.now());
        if (!initial && upcoming) {
          setToast(upcoming);
          playReminderSound();
          window.setTimeout(() => setToast((current) => current?.id === upcoming.id ? null : current), 12_000);
        }
        initial = false;
      } catch {
        // The bell stays available; transient network failures retry on the next poll.
      }
    };
    void refresh();
    const interval = window.setInterval(() => void refresh(), 15_000);
    return () => window.clearInterval(interval);
  }, []);

  const unread = notices.filter((notice) => !notice.read_at).length;
  const markAllRead = async () => {
    await api.markAllNotificationsRead();
    setNotices((current) => current.map((notice) => ({ ...notice, read_at: new Date().toISOString() })));
  };
  const dismiss = async (id: number) => {
    await api.deleteNotification(id);
    setNotices((current) => current.filter((notice) => notice.id !== id));
  };

  return (
    <div className="relative">
      <button
        type="button"
        aria-label="Notifications"
        onClick={() => {
          setOpen((value) => !value);
          void markAllRead();
        }}
        className="relative p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-600"
      >
        <Bell className="w-4 h-4" />
        {unread > 0 && <span className="absolute -top-1 -right-1 min-w-4 h-4 px-1 rounded-full bg-rose-600 text-white text-[9px] leading-4 font-bold">{unread}</span>}
      </button>

      {toast && (
        <div role="alert" className="fixed top-16 right-5 z-40 w-80 rounded-2xl border border-amber-200 bg-white p-4 shadow-xl">
          <div className="flex items-start gap-3">
            <span className="p-2 rounded-xl bg-amber-50 text-amber-700"><CalendarClock className="w-4 h-4" /></span>
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-slate-900">Meeting starts in 5 minutes</div>
              <div className="mt-1 text-sm font-medium text-slate-800">{toast.title}</div>
              <div className="mt-1 text-[11px] text-slate-500">{formatISTDateTime(toast.scheduled_at)}</div>
              <button className="mt-3 text-xs font-semibold text-indigo-700" onClick={() => { if (toast.meeting_id) onOpenMeeting(toast.meeting_id); setToast(null); }}>Open meeting</button>
            </div>
            <button aria-label="Dismiss reminder" onClick={() => setToast(null)} className="text-slate-400 hover:text-slate-700"><X className="w-4 h-4" /></button>
          </div>
        </div>
      )}

      {open && (
        <div className="absolute right-0 top-11 z-30 w-80 max-h-[70vh] overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-xl">
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100">
            <div className="text-sm font-semibold text-slate-900">Notifications</div>
            {notices.length > 0 && <button onClick={() => { void Promise.all(notices.map((notice) => api.deleteNotification(notice.id))); setNotices([]); }} className="text-[11px] text-slate-500 hover:text-rose-600">Clear all</button>}
          </div>
          {notices.length === 0 ? <p className="p-5 text-xs text-slate-500">Meeting reminders will appear here five minutes before they start.</p> : notices.map((notice) => (
                <div key={notice.id} className="flex items-start gap-3 p-4 border-b border-slate-50">
              <CalendarClock className="w-4 h-4 mt-0.5 text-amber-600 shrink-0" />
                <button className="flex-1 text-left" onClick={() => { if (notice.meeting_id) onOpenMeeting(notice.meeting_id); setOpen(false); }}>
                <div className="text-xs font-semibold text-slate-800">{notice.title}</div>
                <div className="mt-1 text-xs text-slate-700">{notice.body || 'Your scheduled meeting is about to start.'}</div>
                <div className="mt-1 text-[10px] text-slate-400">{formatISTDateTime(notice.scheduled_at)}</div>
              </button>
              <button aria-label="Dismiss notification" onClick={() => void dismiss(notice.id)} className="text-slate-300 hover:text-slate-600"><Check className="w-3.5 h-3.5" /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
