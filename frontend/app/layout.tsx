import type { Metadata } from 'next'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import 'maplibre-gl/dist/maplibre-gl.css'
import './globals.css'

export const metadata: Metadata = {
  title: 'PipeSight',
  description: 'Review candidate defects in sewer inspection footage.',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: 'var(--sans)' }}>
        <ErrorBoundary>{children}</ErrorBoundary>
      </body>
    </html>
  )
}
