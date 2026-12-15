import { lazy, Suspense, type ReactNode } from "react";
import { createBrowserRouter, createMemoryRouter, Navigate, RouterProvider } from "react-router";
import { AuthProvider } from "./components/AuthProvider";
import { Layout } from "./components/Layout";
import { RequireAuth } from "./components/RequireAuth";
import Home from "./pages/Home";
import NotFound from "./pages/NotFound";
import { SHARE_BUILD } from "./lib/asset";

const About = lazy(() => import("./pages/About"));
const Guide = lazy(() => import("./pages/Guide"));
const Contact = lazy(() => import("./pages/Contact"));
const Login = lazy(() => import("./pages/Login"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const NewProject = lazy(() => import("./pages/NewProject"));
const ProjectShell = lazy(() => import("./pages/project/ProjectShell"));
const HandStep = lazy(() => import("./pages/project/HandStep"));
const RobotStep = lazy(() => import("./pages/project/RobotStep"));
const ReviewStep = lazy(() => import("./pages/project/ReviewStep"));
const ExportStep = lazy(() => import("./pages/project/ExportStep"));

const page = (el: ReactNode) => <Suspense fallback={<div className="wrap app-page cap">Loading…</div>}>{el}</Suspense>;
const privatePage = (el: ReactNode) => page(<RequireAuth>{el}</RequireAuth>);

const routes = [
  {
    path: "/",
    element: <Layout />,
    children: [
      { index: true, element: <Home /> },
      { path: "about", element: page(<About />) },
      { path: "guide", element: page(<Guide />) },
      { path: "feedback", element: page(<Contact />) },
      { path: "contact", element: <Navigate to="/feedback" replace /> },
      { path: "login", element: page(<Login />) },
      { path: "reset-password", element: page(<ResetPassword />) },
      { path: "dashboard", element: privatePage(<Dashboard />) },
      { path: "new", element: privatePage(<NewProject />) },
      {
        path: "project/:id",
        element: privatePage(<ProjectShell />),
        children: [
          { index: true, element: <Navigate to="hand" replace /> },
          { path: "hand", element: page(<HandStep />) },
          { path: "robot", element: page(<RobotStep />) },
          { path: "review", element: page(<ReviewStep />) },
          { path: "export", element: page(<ExportStep />) },
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
];

// the shareable build lives in a sandboxed frame whose URL cannot change: routes stay in memory
const router = SHARE_BUILD ? createMemoryRouter(routes) : createBrowserRouter(routes);

export function App() {
  return (
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  );
}
