import { useEffect, useRef } from "react";

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (opts: {
            client_id: string;
            callback: (res: { credential?: string }) => void;
          }) => void;
          renderButton: (
            parent: HTMLElement,
            opts: {
              theme?: string;
              size?: string;
              text?: string;
              width?: number;
            },
          ) => void;
        };
      };
    };
  }
}

export function GoogleSignInButton({
  clientId,
  text = "continue_with",
  onCredential,
}: {
  clientId: string;
  text?: "continue_with" | "signin_with" | "signup_with";
  onCredential: (credential: string) => void;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const cbRef = useRef(onCredential);
  cbRef.current = onCredential;

  useEffect(() => {
    let active = true;
    let attempts = 0;

    function mount() {
      if (!active || !hostRef.current) return;
      const gsi = window.google?.accounts?.id;
      if (!gsi) {
        if (attempts++ < 25) window.setTimeout(mount, 200);
        return;
      }
      hostRef.current.innerHTML = "";
      gsi.initialize({
        client_id: clientId,
        callback: (res) => {
          if (res.credential) cbRef.current(res.credential);
        },
      });
      gsi.renderButton(hostRef.current, {
        theme: "outline",
        size: "large",
        text,
        width: 300,
      });
    }

    mount();
    return () => {
      active = false;
    };
  }, [clientId, text]);

  return <div ref={hostRef} className="googleBtnHost" />;
}
