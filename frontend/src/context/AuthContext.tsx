import { createContext, useContext, useState, useEffect, ReactNode } from "react";
import { apiFetch } from "@/lib/apiClient";

interface User {
  name: string;
  email: string;
  picture: string;
  avatar_url: string | null;
  avatar_color: string | null;
  totp_enabled: boolean;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (token: string) => void;
  logout: () => void;
  isAuthenticated: boolean;
  isLoading: boolean;
  /** Re-fetches /auth/me — call after changing the avatar so the sidebar
   * and everywhere else `user` is read picks up the change immediately. */
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  // Starts true so ProtectedRoute can wait for the initial token check
  // instead of redirecting to /login before localStorage has even been read
  // (that redirect used to fire on every first render/page refresh,
  // regardless of whether a valid token existed).
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const savedToken = localStorage.getItem("clipify_token");
    if (savedToken) {
      setToken(savedToken);
      fetchUser();
    } else {
      setIsLoading(false);
    }
  }, []);

  // apiFetch (not raw fetch) — it reads the token from localStorage itself
  // and always sends Accept: application/json, which nginx's routing now
  // depends on to tell an API call apart from a real page navigation. A raw
  // fetch() here was the actual cause of the "reconnect logs me out" bug:
  // it got the SPA's HTML back instead of JSON, which threw inside the
  // try/catch below and triggered logout().
  const fetchUser = async () => {
    try {
      const data = await apiFetch<User>("/auth/me");
      setUser(data);
    } catch {
      logout();
    } finally {
      setIsLoading(false);
    }
  };

  const login = (t: string) => {
    localStorage.setItem("clipify_token", t);
    setToken(t);
    fetchUser();
  };

  const logout = () => {
    localStorage.removeItem("clipify_token");
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, login, logout, isAuthenticated: !!token, isLoading, refreshUser: fetchUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
