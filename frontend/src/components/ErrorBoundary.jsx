import { Component } from 'react'
import { Card, ErrorState } from './ui'

/** Keeps the menu usable if one page fails to draw. */
export default class ErrorBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() { return { failed: true } }

  componentDidCatch(error) { console.error('Page failed to draw:', error) }

  render() {
    if (!this.state.failed) return this.props.children
    return <Card><ErrorState message="This page could not be shown because of an unexpected error." onRetry={() => this.setState({ failed: false })} /></Card>
  }
}
