import { useEffect, useRef, useState } from "react";

import { useTranslations } from "use-intl";
import { useNavigate, useParams } from "react-router";

import { PageMeta } from "@/app/root/page-meta";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { apiErrorDescription } from "@/lib/api/error-description";
import { AuthHeading } from "@/features/identity/ui/auth-heading";
import { portalHomeOf } from "@/features/identity/domain/portal-role";
import { loadPortalAccess } from "@/features/identity/model/portal-session";
import { acceptInvitation } from "@/features/settings/api/team-api";

/**
 * `/app/invitations/:token`: the one-time link from the e-mail. The person is already signed in (the route guard
 * checked it); accepting binds the membership to their profile and opens the account's panel.
 */
export function Component() {
  const t = useTranslations("identity");
  const { token } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);
  const [failed, setFailed] = useState<unknown>(null);
  const started = useRef(-1);

  useEffect(() => {
    if (token === undefined || started.current === attempt) return;
    started.current = attempt;
    void acceptInvitation(token).then(
      async () => {
        const access = await loadPortalAccess(true);
        navigate(access === null ? "/unauthorized" : portalHomeOf(access.roles), { replace: true });
      },
      (error: unknown) => setFailed(error),
    );
  }, [attempt, navigate, token]);

  return (
    <>
      <PageMeta title={t("invitation.title")} />
      <AuthHeading title={t("invitation.title")}>
        {failed === null ? t("invitation.accepting") : t("invitation.failed")}
      </AuthHeading>
      <div className="flex flex-col gap-3">
        {failed === null ? (
          <Spinner className="mx-auto" />
        ) : (
          <>
            <p className="text-destructive text-sm" role="alert">
              {apiErrorDescription(failed)}
            </p>
            <Button
              size="lg"
              onClick={() => {
                setFailed(null);
                setAttempt((value) => value + 1);
              }}
            >
              {t("invitation.retry")}
            </Button>
          </>
        )}
      </div>
    </>
  );
}
