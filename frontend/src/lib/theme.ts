// Palette, card style and small formatting helpers shared by all screens.
export const G = { blue: '#4285F4', red: '#EA4335', yellow: '#FBBC04', green: '#34A853', blue600: '#1a73e8' };

export const CARD = 'rounded-2xl border border-[#dadce0] bg-white shadow-[0_1px_3px_rgba(60,64,67,0.10)]';

export const DOMAIN_COLORS: Record<string, string> = {
  Search: '#4285F4', Ads: '#FBBC04', YouTube: '#EA4335', Android: '#34A853',
  Cloud: '#1a73e8', 'AI Platform': '#a142f4', Payments: '#0F9D58',
  Infra: '#5f6368', Maps: '#F4B400', Workspace: '#4A90D9', Chrome: '#d93025', Undecided: '#9aa0a6',
};

export function domainColor(domain: string | null): string {
  return (domain && DOMAIN_COLORS[domain]) || '#5f6368';
}

const AVATAR_COLORS = ['#4285F4', '#EA4335', '#34A853', '#1a73e8', '#a142f4', '#f9ab00', '#12b5cb'];
export function avatarColor(name: string): string {
  let h = 0;
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
  return AVATAR_COLORS[h % AVATAR_COLORS.length];
}

export function initials(name: string): string {
  return name.split(' ').map(p => p[0]).slice(0, 2).join('');
}

export function levelTone(level: string): string {
  const i = ['L3', 'L4', 'L5', 'L6', 'L7', 'L8'].indexOf(level);
  if (i >= 4) return 'text-[#a142f4]';
  if (i >= 2) return 'text-[#1a73e8]';
  return 'text-[#5f6368]';
}
