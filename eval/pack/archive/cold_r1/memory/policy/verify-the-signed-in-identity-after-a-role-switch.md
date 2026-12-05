# Verify the signed-in identity after a role switch

A role label or switch does not prove the session. After switching roles, confirm the user menu name before asserting permissions. Navigating while signed out lands on the email sign-in form and /api/users/me/ returns 401. Sign-out can leave a loading shell with the previous list still visible until the redirect finishes, so wait for the sign-in form before starting the next account.
