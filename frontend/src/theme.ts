import { createDarkTheme, createLightTheme, type BrandVariants, type Theme } from '@fluentui/react-components';

const vermilion: BrandVariants = {
  10: '#271411', 20: '#3b1c16', 30: '#502319', 40: '#682b1d',
  50: '#80311f', 60: '#963921', 70: '#aa4026', 80: '#b6472c',
  90: '#cd5940', 100: '#df7054', 110: '#ef886b', 120: '#f7a28b',
  130: '#fab8a5', 140: '#fbcbbb', 150: '#fbded4', 160: '#fdefe9',
};

// Shared semantic roles also reach Fluent's portaled menus, dialogs and toasts.
const roles: Partial<Theme> = {
  colorNeutralBackground1: 'var(--surface)',
  colorNeutralBackground2: 'var(--surface-2)',
  colorNeutralBackground3: 'var(--rail)',
  colorNeutralBackground4: 'var(--hover)',
  colorNeutralBackground1Hover: 'var(--hover)',
  colorNeutralBackground1Pressed: 'var(--active-bg)',
  colorSubtleBackgroundHover: 'var(--hover)',
  colorSubtleBackgroundPressed: 'var(--active-bg)',
  colorNeutralBackgroundDisabled: 'var(--hover)',
  colorNeutralForegroundDisabled: 'var(--ink-3)',
  colorNeutralForeground1: 'var(--ink)',
  colorNeutralForeground2: 'var(--ink-2)',
  colorNeutralForeground3: 'var(--ink-3)',
  colorNeutralForeground4: 'var(--ink-3)',
  colorNeutralForegroundOnBrand: 'var(--on-action)',
  colorNeutralStroke1: 'var(--line-strong)',
  colorNeutralStroke2: 'var(--line)',
  colorNeutralStrokeAccessible: 'var(--control-line)',
  colorStrokeFocus2: 'var(--accent)',
  colorBrandBackground: 'var(--action)',
  colorBrandBackgroundHover: 'var(--action-hover)',
  colorBrandBackgroundPressed: 'var(--action-pressed)',
  colorBrandBackgroundSelected: 'var(--action-hover)',
  colorBrandBackground2: 'var(--active-bg)',
  colorBrandForeground1: 'var(--accent)',
  colorBrandForeground2: 'var(--accent)',
  colorCompoundBrandForeground1: 'var(--accent)',
  colorCompoundBrandStroke: 'var(--accent)',
  colorPaletteRedForeground1: 'var(--co-caution)',
  colorPaletteGreenForeground1: 'var(--co-tip)',
};

export const lightTheme: Theme = { ...createLightTheme(vermilion), ...roles };
export const darkTheme: Theme = { ...createDarkTheme(vermilion), ...roles };
