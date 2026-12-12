const APP_ORIGIN = "https://app.gilaniai.site";

const LEGACY_ROUTES: Record<string, string> = {
  "/login": "/login",
  "/onboarding": "/login",
  "/tutor": "/app/chat",
  "/notes": "/app/notes",
  "/quizzes": "/app/quizzes",
  "/planner": "/app/planner",
  "/settings": "/app/settings",
  "/dashboard": "/app",
};

const APP_ROUTE_PREFIXES = ["/app", "/teacher", "/admin"];

function normalizePath(pathname: string): string {
  return pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
}

export default function middleware(request: Request): Response | undefined {
  const source = new URL(request.url);
  const normalizedPath = normalizePath(source.pathname);

  let destinationPath = LEGACY_ROUTES[normalizedPath];

  if (
    !destinationPath &&
    APP_ROUTE_PREFIXES.some(
      (prefix) =>
        normalizedPath === prefix || normalizedPath.startsWith(`${prefix}/`),
    )
  ) {
    destinationPath = source.pathname;
  }

  if (!destinationPath) {
    return undefined;
  }

  const destination = new URL(destinationPath, APP_ORIGIN);
  destination.search = source.search;

  return Response.redirect(destination, 308);
}

export const config = {
  matcher: [
    "/login",
    "/login/",
    "/onboarding",
    "/onboarding/",
    "/app/:path*",
    "/teacher/:path*",
    "/admin/:path*",
    "/tutor",
    "/tutor/",
    "/notes",
    "/notes/",
    "/quizzes",
    "/quizzes/",
    "/planner",
    "/planner/",
    "/settings",
    "/settings/",
    "/dashboard",
    "/dashboard/",
  ],
};
