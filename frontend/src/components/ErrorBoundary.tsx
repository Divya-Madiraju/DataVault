import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";
import { Button, Card } from "@/components/ui";

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || "Unexpected rendering error." };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("DataVault ErrorBoundary caught:", error, info.componentStack);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-[60vh] items-center justify-center p-6">
          <Card className="max-w-md p-6 text-center space-y-3">
            <AlertTriangle className="mx-auto h-8 w-8 text-destructive" />
            <h2 className="text-base font-semibold">Something went wrong</h2>
            <p className="text-xs text-muted-foreground">{this.state.message}</p>
            <Button
              size="sm"
              onClick={() => {
                this.setState({ hasError: false, message: "" });
                window.location.assign("/");
              }}
            >
              Return to Dashboard
            </Button>
          </Card>
        </div>
      );
    }
    return this.props.children;
  }
}
