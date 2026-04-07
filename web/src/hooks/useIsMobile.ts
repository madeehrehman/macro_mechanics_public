import { useState, useEffect } from 'react'

/**
 * Hook to detect if user is on a mobile/small screen device
 * Returns true for screens < 1024px (tablets and below)
 */
export function useIsMobile(): boolean {
  const [isMobile, setIsMobile] = useState(false)

  useEffect(() => {
    const checkMobile = () => {
      // Consider < 1024px as mobile (tablets and phones)
      setIsMobile(window.innerWidth < 1024)
    }

    // Check on mount
    checkMobile()

    // Check on resize
    window.addEventListener('resize', checkMobile)

    return () => {
      window.removeEventListener('resize', checkMobile)
    }
  }, [])

  return isMobile
}

