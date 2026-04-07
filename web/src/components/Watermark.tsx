/**
 * Professional Watermark Component for Dashboard Protection
 * 
 * Provides multiple watermarking strategies:
 * 1. Subtle overlay watermark (diagonal pattern)
 * 2. Footer copyright notice
 * 3. Chart-specific watermark (for Recharts components)
 * 
 * Usage:
 * - Global: Add <Watermark /> to Layout component
 * - Chart-specific: Wrap charts with <WatermarkedChart> component
 * - Footer: Add <CopyrightFooter /> to page footers
 */

import React from 'react'

interface WatermarkProps {
  /**
   * Text to display in watermark (default: company name)
   */
  text?: string
  /**
   * Opacity of watermark (0-1, default: 0.08 for subtle)
   */
  opacity?: number
  /**
   * Size of watermark text
   */
  fontSize?: number
  /**
   * Rotate angle in degrees (default: -45 for diagonal)
   */
  angle?: number
  /**
   * Color of watermark (default: slate-400)
   */
  color?: string
  /**
   * Whether to show copyright symbol
   */
  showCopyright?: boolean
  /**
   * Year for copyright (default: current year)
   */
  year?: number
}

/**
 * Subtle diagonal overlay watermark
 * Use as fixed overlay on entire dashboard
 */
export function WatermarkOverlay({
  text = 'Asanee AI',
  opacity = 0.1,
  fontSize = 17,
  angle = -45,
  color = 'rgb(148, 163, 184)', // slate-400
  showCopyright = true,
  year = new Date().getFullYear(),
}: WatermarkProps) {
  const watermarkText = showCopyright ? `© ${year} ${text}` : text

  return (
    <div
      className="fixed inset-0 pointer-events-none z-[9998] select-none"
      aria-hidden="true"
    >
      {/* Text watermark pattern only - no stripe pattern */}
      <div
        className="absolute inset-0"
        style={{
          backgroundImage: `url("data:image/svg+xml,%3Csvg width='250' height='150' xmlns='http://www.w3.org/2000/svg'%3E%3Ctext x='50%25' y='50%25' font-size='${fontSize}' fill='${encodeURIComponent(color)}' opacity='${opacity}' text-anchor='middle' dominant-baseline='middle' transform='rotate(${angle} 125 75)' font-family='system-ui, -apple-system, sans-serif' font-weight='600'%3E${encodeURIComponent(watermarkText)}%3C/text%3E%3C/svg%3E")`,
          backgroundRepeat: 'repeat',
          backgroundPosition: '0 0',
        }}
      />
    </div>
  )
}

/**
 * Footer copyright notice
 * Use at bottom of pages/dashboards
 */
export function CopyrightFooter({
  company = 'dabuntu',
  year = new Date().getFullYear(),
  additionalText,
  className = '',
}: {
  company?: string
  year?: number
  additionalText?: string
  className?: string
}) {
  return (
    <footer className={`border-t border-slate-800 bg-slate-900/50 py-2 px-4 ${className}`}>
      <div className="max-w-[2400px] mx-auto flex items-center justify-between text-xs text-slate-500">
        <div className="flex items-center gap-4">
          <span>© {year} {company}. All rights reserved.</span>
          {additionalText && <span className="text-slate-600">•</span>}
          {additionalText && <span>{additionalText}</span>}
        </div>
        <div className="text-slate-600">
          Proprietary and Confidential
        </div>
      </div>
    </footer>
  )
}

/**
 * Chart-specific watermark (for Recharts)
 * Renders as SVG element overlaid on chart
 */
export function ChartWatermark({
  text = 'Asanee AI',
  opacity = 0.1,
  fontSize = 24,
  x = '50%',
  y = '50%',
  angle = -45,
}: {
  text?: string
  opacity?: number
  fontSize?: number
  x?: string | number
  y?: string | number
  angle?: number
}) {
  return (
    <g>
      <defs>
        <pattern
          id="chart-watermark"
          patternUnits="userSpaceOnUse"
          width="200"
          height="200"
          patternTransform={`rotate(${angle})`}
        >
          <text
            x="100"
            y="100"
            fontSize={fontSize}
            fill="rgb(148, 163, 184)"
            opacity={opacity}
            textAnchor="middle"
            dominantBaseline="middle"
            fontFamily="system-ui, -apple-system, sans-serif"
            fontWeight="600"
          >
            {text}
          </text>
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#chart-watermark)" pointerEvents="none" />
    </g>
  )
}

/**
 * User-specific watermark (optional, for licensed versions)
 * Displays user email/username in watermark
 */
export function UserWatermark({
  userInfo,
  opacity = 0.06,
}: {
  userInfo: string
  opacity?: number
}) {
  return (
    <div
      className="fixed inset-0 pointer-events-none z-[9998] select-none"
      style={{
        backgroundImage: `repeating-linear-gradient(
          -45deg,
          transparent,
          transparent 200px,
          rgba(148, 163, 184, ${opacity}) 200px,
          rgba(148, 163, 184, ${opacity}) 250px
        )`,
      }}
      aria-hidden="true"
    >
      <div
        className="absolute inset-0 flex items-center justify-center"
        style={{
          backgroundImage: `url("data:image/svg+xml,%3Csvg width='600' height='300' xmlns='http://www.w3.org/2000/svg'%3E%3Ctext x='50%25' y='50%25' font-size='24' fill='rgb(148,163,184)' opacity='${opacity}' text-anchor='middle' dominant-baseline='middle' transform='rotate(-45 300 150)' font-family='monospace'%3E${encodeURIComponent(userInfo)}%3C/text%3E%3C/svg%3E")`,
          backgroundRepeat: 'repeat',
        }}
      />
    </div>
  )
}

/**
 * Main Watermark component with configurable options
 * Combines overlay watermark with optional user watermark
 */
export default function Watermark({
  enabled = true,
  text,
  opacity,
  fontSize,
  angle,
  color,
  showCopyright,
  year,
  userInfo,
  mode = 'overlay', // 'overlay' | 'footer' | 'both' | 'user'
}: WatermarkProps & {
  enabled?: boolean
  userInfo?: string
  mode?: 'overlay' | 'footer' | 'both' | 'user'
}) {
  if (!enabled) return null

  switch (mode) {
    case 'overlay':
      return (
        <WatermarkOverlay
          text={text}
          opacity={opacity}
          fontSize={fontSize}
          angle={angle}
          color={color}
          showCopyright={showCopyright}
          year={year}
        />
      )
    case 'footer':
      return (
        <CopyrightFooter
          company={text}
          year={year}
        />
      )
    case 'both':
      return (
        <>
          <WatermarkOverlay
            text={text}
            opacity={opacity}
            fontSize={fontSize}
            angle={angle}
            color={color}
            showCopyright={showCopyright}
            year={year}
          />
          <CopyrightFooter company={text} year={year} />
        </>
      )
    case 'user':
      return userInfo ? (
        <UserWatermark userInfo={userInfo} opacity={opacity} />
      ) : (
        <WatermarkOverlay
          text={text}
          opacity={opacity}
          fontSize={fontSize}
          angle={angle}
          color={color}
          showCopyright={showCopyright}
          year={year}
        />
      )
    default:
      return null
  }
}

