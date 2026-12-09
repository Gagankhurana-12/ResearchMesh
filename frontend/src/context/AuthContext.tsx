import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import {
  fetchCurrentUser,
  loginUser,
  registerUser,
  setUnauthorizedHandler,
} from "../api/client";
import type {
  LoginRequest,
  RegisterRequest,
  UserResponse,
} from "../types/api";
import { useToast } from "./ToastContext";

const TOKEN_STORAGE_KEY = "researchmesh_access_token";

interface AuthContextValue {
  token: string | null;
  user: UserResponse | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  sessionExpired: boolean;
  clearSessionExpired: () => void;
  login: (payload: LoginRequest) => Promise<void>;
  register: (payload: RegisterRequest) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const { showToast } = useToast();
  const [token, setToken] = useState<string | null>(() => {
    try {
      return localStorage.getItem(TOKEN_STORAGE_KEY);
    } catch {
      return null;
    }
  });
  const [user, setUser] = useState<UserResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(token));
  const [sessionExpired, setSessionExpired] = useState<boolean>(false);

  const handleSessionExpired = useCallback(() => {
    try {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    } catch {
      // Ignore storage errors
    }
    setToken(null);
    setUser(null);
    setSessionExpired(true);
    showToast("Your session expired. Please sign in again.", "error");
  }, [showToast]);

  useEffect(() => {
    setUnauthorizedHandler(handleSessionExpired);
    return () => setUnauthorizedHandler(null);
  }, [handleSessionExpired]);

  useEffect(() => {
    if (!token) {
      setUser(null);
      setIsLoading(false);
      return;
    }

    const controller = new AbortController();
    setIsLoading(true);
    fetchCurrentUser(token, controller.signal)
      .then((me) => {
        setUser(me);
        setSessionExpired(false);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        // If fetchCurrentUser failed with 401, handleSessionExpired already cleared state
        if (token && !user) {
          try {
            localStorage.removeItem(TOKEN_STORAGE_KEY);
          } catch {
            // ignore
          }
          setToken(null);
          setUser(null);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => controller.abort();
  }, [token]);

  const login = useCallback(async (payload: LoginRequest) => {
    const result = await loginUser(payload);
    try {
      localStorage.setItem(TOKEN_STORAGE_KEY, result.access_token);
    } catch {
      // ignore
    }
    setSessionExpired(false);
    setToken(result.access_token);
    setUser(result.user);
  }, []);

  const register = useCallback(
    async (payload: RegisterRequest) => {
      await registerUser(payload);
      await login({ email: payload.email, password: payload.password });
    },
    [login],
  );

  const logout = useCallback(() => {
    try {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    } catch {
      // ignore
    }
    setSessionExpired(false);
    setToken(null);
    setUser(null);
    showToast("Signed out cleanly.", "info");
  }, [showToast]);

  const refreshUser = useCallback(async () => {
    if (!token) return;
    const me = await fetchCurrentUser(token);
    setUser(me);
  }, [token]);

  const clearSessionExpired = useCallback(() => {
    setSessionExpired(false);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        isLoading,
        isAuthenticated: Boolean(token && user),
        sessionExpired,
        clearSessionExpired,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
