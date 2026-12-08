import { useState } from 'react';
import { Button, MessageBar, Spinner } from '@fluentui/react-components';
import { SparkLogo } from './SparkLogo';

const ERROR_MESSAGES: Record<string, string> = {
  invalid_state: 'The sign-in attempt expired or could not be verified. Please try again.',
  token_exchange: 'Microsoft did not accept the sign-in. Check the backend log and the app registration redirect URI.',
  access_denied: 'Sign-in was cancelled or denied. A work account in this tenant is required.',
};

const bi = (name: string, size: number) => (
  <i className={`bi ${name}`} style={{ fontSize: size }} aria-hidden="true" />
);

const FEATURES = [
  {
    icon: 'bi-search',
    title: 'Ask anything',
    desc: 'Natural-language search across every indexed document, email and file.',
  },
  {
    icon: 'bi-cloud-arrow-down',
    title: 'Stay in sync',
    desc: 'Pull SharePoint folders into your knowledge base and keep them fresh automatically.',
  },
  {
    icon: 'bi-bar-chart-line',
    title: 'Data on tap',
    desc: 'Query Power BI datasets with plain questions - or straight DAX when you prefer.',
  },
  {
    icon: 'bi-shield-check',
    title: 'Private by design',
    desc: 'Runs on your own machine. Your documents stay where you put them.',
  },
];

const BENEFITS = [
  { icon: 'bi-person-badge', text: 'Single sign-on with your Microsoft 365 identity' },
  { icon: 'bi-lock', text: 'Signed, encrypted session - no passwords stored here' },
  { icon: 'bi-clock-history', text: 'Stay signed in for 12 hours, one click to return' },
];

export function SignInPage({ ssoConfigured = true }: SignInPageProps) {
  const [starting, setStarting] = useState(false);
  const errorCode = new URLSearchParams(window.location.search).get('auth_error');

  const startSignIn = () => {
    setStarting(true);
    window.location.href = '/auth/login';
  };

  return (
    <div className="signin-root">
      <section className="signin-brand">
        <div className="signin-brand-head">
          <SparkLogo size={28} />
          <span>ChatUI</span>
        </div>

        <h1 className="signin-brand-title">
          Your enterprise knowledge,
          <br />
          one conversation.
        </h1>
        <p className="signin-brand-sub">
          Documents, SharePoint sites and Power BI datasets — indexed, connected and answerable
          in a single Copilot-style chat with citations you can trust.
        </p>

        <div className="signin-features">
          {FEATURES.map((f) => (
            <div key={f.title} className="signin-feature">
              <span className="signin-feature-icon">
                {bi(f.icon, 17)}
              </span>
              <span>
                <span className="signin-feature-title">{f.title}</span>
                <span className="signin-feature-desc">{f.desc}</span>
              </span>
            </div>
          ))}
        </div>

        {/* miniature product preview */}
        <div className="signin-preview" aria-hidden="true">
          <div className="signin-preview-user">What's our Q4 budget status?</div>
          <div className="signin-preview-assistant">
            <span className="signin-preview-spark">
              <SparkLogo size={15} />
            </span>
            <div className="signin-preview-body">
              Q4 spend is <b>EUR 178k</b> — above plan by 8%.
              <div className="signin-preview-srcs">
                <span className="signin-preview-chip">
                  <i className="bi bi-file-earmark-excel" /> budget.xlsx
                </span>
                <span className="signin-preview-chip">
                  <i className="bi bi-cloud" /> SharePoint
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* --------------------------------------------------- sign-in card -- */}
      <section className="signin-side">
        <div className="signin-card">
          <i className="bi bi-person-lock signin-account-icon" aria-hidden="true" />
          <h2 className="signin-title">Welcome back</h2>
          <p className="signin-sub">Sign in with your work account to unlock your knowledge assistant.</p>

          {errorCode && (
            <MessageBar intent="error" className="signin-error">
              {ERROR_MESSAGES[errorCode] ?? 'Sign-in failed. Please try again.'}
            </MessageBar>
          )}

          {ssoConfigured ? (
            <>
              <div className="signin-sso-chip">
                {bi('bi-shield-check', 14)}
                Single sign-on &middot; Microsoft Entra ID
              </div>
              <Button
                className="signin-btn"
                appearance="primary"
                size="large"
                icon={starting ? <Spinner size="tiny" /> : bi('bi-box-arrow-in-right', 17)}
                disabled={starting}
                onClick={startSignIn}
              >
                {starting ? 'Redirecting to Microsoft...' : 'Sign in with your work account'}
              </Button>
            </>
          ) : (
            <MessageBar intent="warning" className="signin-error">
              SSO is not configured on the backend. Set AZURE_TENANT_ID, AZURE_CLIENT_ID and
              AZURE_CLIENT_SECRET in backend/.env, then restart.
            </MessageBar>
          )}

          <ul className="signin-benefits">
            {BENEFITS.map((b) => (
              <li key={b.text}>
                {bi(b.icon, 14)}
                {b.text}
              </li>
            ))}
          </ul>

          <p className="signin-footnote">
            <i className="bi bi-hdd-network" aria-hidden="true" /> Your session is issued by this
            server and verified against Microsoft Entra ID
          </p>
        </div>
      </section>
    </div>
  );
}

interface SignInPageProps {
  ssoConfigured?: boolean;
}
