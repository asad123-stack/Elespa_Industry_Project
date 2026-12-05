import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Screen crashed", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <section className="screen-page">
          <div className="panel page-empty">
            <h1>Screen unavailable</h1>
            <p>
              This screen encountered an unexpected error. Other routes remain
              available.
            </p>
            <button
              className="button button-primary"
              onClick={() => this.setState({ error: null })}
            >
              Try again
            </button>
          </div>
        </section>
      );
    }
    return this.props.children;
  }
}
