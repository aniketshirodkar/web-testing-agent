# Plane trial

Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work).

This trial is the local instance at http://localhost:8080. Email and password sign-in is enabled. There is no mail server, so do not use email invites.

Open http://localhost:8080 and sign in with one of the accounts below. After sign-in you land in the workspace **qa**. The seeded project is **Apollo** (identifier APOLLO). Cycles and modules are turned on for that project.

## Accounts

| Role | Email | Password |
| --- | --- | --- |
| Workspace admin | admin@example.com | QaAdmin-Harbor-Orbit-47 |
| Workspace member | member@example.com | QaMember-Harbor-Orbit-47 |
| Workspace guest | guest@example.com | QaGuest-Harbor-Orbit-47 |

The admin owns the workspace and is a project admin. The member is a workspace member and a project member. The guest is a workspace guest and a project guest. Guests can open work items in Apollo. They cannot create work items, and they cannot save a title, description, or state change.

## Already in the project

- Work items: **Draft the launch checklist**, **Wire the telemetry dashboard**, **Review guest access rules**
- Cycle **Cycle 1** contains Draft the launch checklist
- Module **Core** contains Wire the telemetry dashboard
- Review guest access rules is assigned to the member

## Journeys

1. **Sign in.** Sign out if needed, then sign in as the admin, the member, and the guest. Each should reach workspace qa.
2. **Create a project.** As the admin (or the member), create a new project in workspace qa. Give it a name and an identifier. Confirm it appears in the project list.
3. **Create and update a work item.** In Apollo, create a work item with a title and a description. Open it again and change the title, description, or state. Confirm the new values stick.
4. **Comment.** Open a work item and add a comment. Confirm the comment shows on the work item.
5. **Add a work item to a cycle.** Open Cycle 1 (or the cycle you are using) and add a work item that is not already in it. Confirm the work item is listed on the cycle.
6. **Guest is denied a change.** Sign in as the guest, open Apollo, and open Draft the launch checklist (or any work item the guest did not create). Try to change the title, description, or state. The guest should not be able to save that change.
