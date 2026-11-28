import { Link } from "react-router-dom";
import { useUser } from "../context/UserContext";

export default function Navbar() {
  const { users, currentUser, switchUser } = useUser();

  return (
    <header className="navbar">
      <div className="navbar-inner">
        <Link to="/" className="navbar-brand">
          CollabDocs
        </Link>

        <div className="navbar-user">
          <label htmlFor="user-switcher" className="user-label">
            Active user:
          </label>
          <select
            id="user-switcher"
            className="user-select"
            value={currentUser ? String(currentUser.id) : ""}
            onChange={(e) => switchUser(e.target.value)}
            disabled={users.length === 0}
          >
            {users.map((user) => (
              <option key={user.id} value={String(user.id)}>
                {user.name} ({user.email})
              </option>
            ))}
          </select>
        </div>
      </div>
    </header>
  );
}
