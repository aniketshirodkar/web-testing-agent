# A role switch can drop the session

Switching role and then opening a deep link can land on the email step with the current-user request unauthorized. Finish the two-step sign-in for the new role before treating later actions as that role. Do not assume the previous session survived.
