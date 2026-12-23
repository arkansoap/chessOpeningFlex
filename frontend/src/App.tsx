import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";

import { useLogout, useMe } from "./hooks/useAuth";
import { useDueCount } from "./hooks/useTraining";
import HomePage from "./pages/HomePage";
import LeaksPage from "./pages/LeaksPage";
import TrainingPage from "./pages/TrainingPage";
import ExplorerPage from "./pages/explorer/ExplorerPage";
import RepertoirePage from "./pages/repertoire/RepertoirePage";
import ExercisesPage from "./pages/tactics/ExercisesPage";
import MissedPage from "./pages/tactics/MissedPage";

interface NavPage {
  to: string;
  label: string;
  short?: string;
  icon: string;
}

const HOME: NavPage = { to: "/", label: "Accueil", icon: "M3 11.5 12 4l9 7.5M5.5 10v9.5h13V10" };

/** A part of the app: one entry of the bottom bar, a group of the side rail. */
interface Section extends NavPage {
  pages: NavPage[];
}

const TRAINING = "/opening/entrainement";

const SECTIONS: Section[] = [
  {
    to: "/opening",
    label: "Opening",
    // A pawn.
    icon: "M12 4a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM9 10.5h6M10.2 10.5c0 3.3-1.4 5.6-3.2 7.5h10c-1.8-1.9-3.2-4.2-3.2-7.5M6 20.5h12",
    pages: [
      { to: "/opening/ouvertures", label: "Mes ouvertures", short: "Ouvertures", icon: "M12 4v6m0 0-6 4v6m6-10 6 4v6M12 10v10" },
      { to: "/opening/fuites", label: "Mes fuites", short: "Fuites", icon: "M12 3.5 21 19.5H3zM12 10v4.5m0 2.5v.5" },
      { to: "/opening/repertoire", label: "Répertoire", icon: "M5 4.5h11a3 3 0 0 1 3 3v12H8a3 3 0 0 1-3-3zm0 12a3 3 0 0 1 3-3h11" },
      { to: TRAINING, label: "Entraînement", short: "Réviser", icon: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zm0-4a5 5 0 1 0 0-10 5 5 0 0 0 0 10zm0-4a1 1 0 1 0 0-2 1 1 0 0 0 0 2z" },
    ],
  },
  {
    to: "/tactique",
    label: "Tactique",
    // A flash.
    icon: "M13 2.5 4.5 13.5h6.5l-1 8 8.5-11h-6.5z",
    pages: [
      // A light bulb.
      { to: "/tactique/exercices", label: "Exercices", icon: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z" },
      { to: "/tactique/occasions", label: "Occasions manquées", short: "Occasions", icon: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17zM12 3.5v4m0 9v4M3.5 12h4m9 0h4" },
    ],
  },
];

/** Addresses from before the Opening menu, kept for bookmarks and open tabs. */
const MOVED: Record<string, string> = {
  "/ouvertures": "/opening/ouvertures",
  "/fuites": "/opening/fuites",
  "/repertoire": "/opening/repertoire",
  "/entrainement": TRAINING,
};

function Icon({ path, className }: { path: string; className: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path d={path} />
    </svg>
  );
}

const itemClass = (extra: string) => ({ isActive }: { isActive: boolean }) =>
  `nav__item ${extra}${isActive ? " nav__item--active" : ""}`;

/**
 * App shell. On a phone or a tablet, a bottom bar within thumb reach holds the parts of
 * the app, and the pages of the current part are tabs at the top. On a computer, a side
 * rail lists every page, grouped by part.
 */
export default function App() {
  // The badge follows the cache: an answer or a new repertoire move refreshes it.
  const due = useDueCount();
  const me = useMe();
  const logout = useLogout();
  const { pathname } = useLocation();
  const current = SECTIONS.find((s) => pathname.startsWith(s.to));
  const badge = (to: string) => (to === TRAINING || to === "/opening") && due > 0 && <span className="badge">{due}</span>;

  return (
    <div className="app">
      <nav className="nav" aria-label="Navigation principale">
        <div className="nav__brand">Chess &amp; Flex</div>
        <NavLink to={HOME.to} end className={itemClass("")}>
          <Icon path={HOME.icon} className="nav__icon" />
          <span className="nav__label">{HOME.label}</span>
        </NavLink>
        {SECTIONS.map((section) => (
          <div key={section.to} className="nav__section">
            {/* Phone and tablet: the part as one entry, its pages are tabs on the page. */}
            <NavLink to={section.to} className={itemClass("nav__item--part")}>
              <Icon path={section.icon} className="nav__icon" />
              <span className="nav__label">{section.label}</span>
              {badge(section.to)}
            </NavLink>
            {/* Computer: the part as a heading, its pages under it. */}
            <div className="nav__group" aria-hidden="true">
              <Icon path={section.icon} className="nav__icon" />
              {section.label}
            </div>
            {section.pages.map((page) => (
              <NavLink key={page.to} to={page.to} className={itemClass("nav__item--page")}>
                <Icon path={page.icon} className="nav__icon" />
                <span className="nav__label">{page.label}</span>
                {badge(page.to)}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <main className="main">
        {/* A part with a single page needs no tabs. */}
        {current && current.pages.length > 1 && (
          <nav className="subnav" aria-label={current.label}>
            {current.pages.map((page) => (
              <NavLink
                key={page.to}
                to={page.to}
                className={({ isActive }) => `subnav__item${isActive ? " subnav__item--active" : ""}`}
              >
                <Icon path={page.icon} className="subnav__icon" />
                <span className="nav__label">{page.short ?? page.label}</span>
                {badge(page.to)}
              </NavLink>
            ))}
          </nav>
        )}
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/opening" element={<Navigate to="/opening/ouvertures" replace />} />
          <Route path="/opening/ouvertures" element={<ExplorerPage />} />
          <Route path="/opening/fuites" element={<LeaksPage />} />
          <Route path="/opening/repertoire" element={<RepertoirePage />} />
          <Route path={TRAINING} element={<TrainingPage />} />
          <Route path="/tactique" element={<Navigate to="/tactique/exercices" replace />} />
          <Route path="/tactique/exercices" element={<ExercisesPage />} />
          <Route path="/tactique/occasions" element={<MissedPage />} />
          {Object.entries(MOVED).map(([from, to]) => (
            <Route key={from} path={from} element={<Moved to={to} />} />
          ))}
          <Route path="*" element={<HomePage />} />
        </Routes>
        <footer className="account">
          <span>Connecté : {me.data?.username}</span>
          <button type="button" className="linklike" onClick={() => logout.mutate()} disabled={logout.isPending}>
            Se déconnecter
          </button>
        </footer>
      </main>
    </div>
  );
}

/** An old address: the same page at its new one, with its query (the line, the tab…). */
function Moved({ to }: { to: string }) {
  const { search } = useLocation();
  return <Navigate to={`${to}${search}`} replace />;
}
