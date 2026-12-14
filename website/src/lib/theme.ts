import { useCallback, useSyncExternalStore } from 'react'

export type Theme = 'dark' | 'light'

/** Dark is the default; a stored choice of "light" overrides it. */
export const DEFAULT_THEME: Theme = 'dark'
export const THEME_STORAGE_KEY = 'theme'

/**
 * Runs in <head> before first paint so a visitor who picked light mode
 * never sees a flash of the dark theme.
 */
export const themeInitScript = `(function(){try{if(localStorage.getItem('${THEME_STORAGE_KEY}')==='light'){document.documentElement.classList.remove('dark');document.documentElement.style.colorScheme='light'}}catch(e){}})()`

const readTheme = (): Theme =>
  document.documentElement.classList.contains('dark') ? 'dark' : 'light'

export function applyTheme(theme: Theme) {
  const root = document.documentElement
  root.classList.toggle('dark', theme === 'dark')
  root.style.colorScheme = theme
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme)
  } catch {
    // storage unavailable (private mode etc.) — the choice just won't persist
  }
}

function subscribe(onChange: () => void) {
  const mo = new MutationObserver(onChange)
  mo.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['class'],
  })
  return () => mo.disconnect()
}

/** Current theme, kept in sync with the `dark` class on <html>. */
export function useTheme() {
  const theme = useSyncExternalStore<Theme>(
    subscribe,
    readTheme,
    () => DEFAULT_THEME,
  )
  const toggle = useCallback(
    () => applyTheme(readTheme() === 'dark' ? 'light' : 'dark'),
    [],
  )
  return { theme, toggle }
}
