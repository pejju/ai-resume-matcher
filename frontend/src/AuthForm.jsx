import { useState } from "react";
import { errorMessage, login, register, setToken } from "./api";

export default function AuthForm({ onLoggedIn }) {
  const [mode, setMode] = useState("login"); // "login" or "register"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const isRegister = mode === "register";

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (isRegister) await register(email, password);
      const token = await login(email, password);
      setToken(token);
      onLoggedIn();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="card auth" onSubmit={handleSubmit}>
      <h2>{isRegister ? "Create an account" : "Log in"}</h2>
      <label>
        Email
        <input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </label>
      <label>
        Password
        <input
          type="password"
          autoComplete={isRegister ? "new-password" : "current-password"}
          minLength={8}
          maxLength={72}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        {isRegister && <span className="muted small">At least 8 characters</span>}
      </label>
      <button type="submit" disabled={loading}>
        {loading ? "Please wait…" : isRegister ? "Sign up" : "Log in"}
      </button>
      {error && <p className="error">{error}</p>}
      <p className="muted small switch">
        {isRegister ? "Already have an account?" : "New here?"}{" "}
        <button
          type="button"
          className="link"
          onClick={() => {
            setMode(isRegister ? "login" : "register");
            setError("");
          }}
        >
          {isRegister ? "Log in" : "Create an account"}
        </button>
      </p>
    </form>
  );
}
