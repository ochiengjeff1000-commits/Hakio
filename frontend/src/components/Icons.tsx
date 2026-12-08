const P = ({ d }: { d: string }) => <path d={d} strokeLinecap="round" strokeLinejoin="round" />;
const ICONS: Record<string, string> = {
  home: "M3 11l9-8 9 8M5 10v10h14V10",
  shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4",
  building: "M4 21V5a1 1 0 011-1h8a1 1 0 011 1v16M14 9h5a1 1 0 011 1v11M8 8h2M8 12h2M8 16h2M3 21h18",
  bell: "M6 9a6 6 0 1112 0c0 6 2 7 2 7H4s2-1 2-7zM10 20a2 2 0 004 0",
  user: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c0-4 4-6 8-6s8 2 8 6",
  lock: "M6 11h12v9H6zM8 11V8a4 4 0 118 0v3",
  gear: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12l2-1-2-4-2 .5-1.5-1L15 4H9l-.5 2.5-1.5 1L5 7l-2 4 2 1v2l-2 1 2 4 2-.5 1.5 1L9 20h6l.5-2.5 1.5-1 2 .5 2-4-2-1v-2z",
  menu: "M4 6h16M4 12h16M4 18h16", close: "M6 6l12 12M18 6L6 18",
  check: "M5 12l5 5 9-10", tag: "M3 12V4h8l10 10-8 8L3 12zM7.5 8.5h.01", bag: "M5 8h14l-1 12H6L5 8zM9 8a3 3 0 016 0", chat: "M4 5h16v11H9l-5 4V5z", card: "M3 6h18v12H3zM3 10h18", out: "M10 4H5v16h5M15 8l4 4-4 4M19 12H9",
};
export function Icon({ name, className = "h-5 w-5" }: { name: keyof typeof ICONS | string; className?: string }) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={className} aria-hidden="true"><P d={ICONS[name]} /></svg>;
}
