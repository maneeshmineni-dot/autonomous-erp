import { useState } from 'react';
import { GoogleLogin } from '@react-oauth/google';
import { useAuth } from './AuthContext';
import { ShieldCheck, Zap } from 'lucide-react';
import { createApiClient } from './api';

function Login() {
  const { login } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const googleClientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;

  return (
    <div className="flex-1 flex flex-col items-center justify-center p-6 animate-in fade-in duration-1000 relative z-10 w-full h-full">
      
      {/* Decorative logo/icon */}
      <div className="mb-8 p-4 rounded-full bg-white/5 border border-white/10 shadow-[0_0_40px_rgba(139,92,246,0.3)]">
        <Zap className="w-12 h-12 text-pink-400" />
      </div>

      <div className="text-center mb-10 max-w-lg">
        <h1 className="text-4xl sm:text-5xl font-bold mb-4 tracking-tight glow-text-purple">
          Autonomous ERP
        </h1>
        <p className="text-gray-400 text-lg leading-relaxed">
          AI-driven procurement, automated stock management, and financial reconciliation connected directly to your ledger.
        </p>
      </div>

      {/* Login Card */}
      <div className="glass-panel w-full max-w-md flex flex-col items-center p-14 space-y-10 rounded-3xl relative overflow-hidden">
        {/* Glow effect inside card */}
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-3/4 h-32 bg-brand-purple/20 blur-[60px] pointer-events-none rounded-full" />
        
        <div className="text-center z-10 w-full space-y-2">
          <h2 className="text-2xl font-semibold text-white">Access Gateway</h2>
          <p className="text-sm text-gray-400 flex items-center justify-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-400" /> Secure Google OAuth Authentication
          </p>
        </div>

        {/* Real Google Sign-In Button */}
        <div className="z-10 flex flex-col items-center gap-3">
          {!googleClientId ? (
            <p className="text-sm text-amber-300 text-center" role="alert">
              VITE_GOOGLE_CLIENT_ID is not configured.
            </p>
          ) : loading ? (
            <p className="text-sm text-gray-300">Signing you in...</p>
          ) : (
            <GoogleLogin
              theme="filled_black"
              shape="pill"
              size="large"
              onSuccess={async (credentialResponse) => {
                if (!credentialResponse.credential) {
                  setError('Google did not return a credential.');
                  return;
                }
                try {
                  setError(null);
                  setLoading(true);
                  const response = await createApiClient().post('/auth/login', {
                    credential: credentialResponse.credential,
                  });
                  login(response.data.token, response.data.name);
                } catch (err: any) {
                  const detail = err?.response?.data?.detail;
                  setError(detail || 'Login failed. Ensure backend is running.');
                } finally {
                  setLoading(false);
                }
              }}
              onError={() => {
                setError('Google Sign-In failed. Check Authorized JavaScript origins.');
              }}
            />
          )}
        </div>

        {error && <p className="z-10 text-sm text-red-300 text-center" role="alert">{error}</p>}
      </div>
      
      <div className="mt-12 text-xs text-gray-600 font-mono text-center">
        <p>SYSTEM STATUS: ONLINE | APEX ENGINE: IDLE</p>
        <p className="mt-1">© 2026 Procurement Agent Architecture</p>
      </div>
    </div>
  );
}

export default Login;
