import { Link, useLocation } from 'react-router-dom';

export function Navbar() {
  const location = useLocation();

  const links = [
    { to: '/', label: 'Dashboard' },
    { to: '/invoices', label: 'Invoices' },
  ];

  return (
    <nav className="navbar">
      <div className="navbar-brand">AP Autopilot · Review Console</div>
      <div className="navbar-nav">
        {links.map((link) => (
          <a
            key={link.to}
            href={link.to}
            className={`nav-link${location.pathname === link.to ? ' active' : ''}`}
          >
            {link.label}
          </a>
        ))}
        <a href="#" className="nav-link">
          ⚙️ Settings
        </a>
      </div>
    </nav>
  );
}
