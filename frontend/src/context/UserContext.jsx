import { createContext, useContext, useEffect, useState } from "react";
import { api } from "../api/client";

const UserContext = createContext(null);

export function UserProvider({ children }) {
  const [users, setUsers] = useState([]);
  const [currentUser, setCurrentUser] = useState(null);
  const [loadingUsers, setLoadingUsers] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function loadUsers() {
      try {
        const list = await api.get("/api/users");
        if (cancelled) return;
        setUsers(list);

        const savedId = localStorage.getItem("activeUserId");
        const matched = list.find((u) => String(u.id) === String(savedId)) || list[0] || null;
        if (matched) {
          localStorage.setItem("activeUserId", String(matched.id));
          setCurrentUser(matched);
        }
      } catch (err) {
        console.error("Failed to load users:", err);
      } finally {
        if (!cancelled) setLoadingUsers(false);
      }
    }

    loadUsers();
    return () => {
      cancelled = true;
    };
  }, []);

  const switchUser = (userId) => {
    const matched = users.find((u) => String(u.id) === String(userId));
    if (matched) {
      localStorage.setItem("activeUserId", String(matched.id));
      setCurrentUser(matched);
    }
  };

  return (
    <UserContext.Provider value={{ users, currentUser, switchUser, loadingUsers }}>
      {children}
    </UserContext.Provider>
  );
}

export function useUser() {
  const ctx = useContext(UserContext);
  if (!ctx) {
    throw new Error("useUser must be used within UserProvider");
  }
  return ctx;
}
