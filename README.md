# One Stop Smart Homes 1.0.2

The admin Shade popup now recognizes schedules triggered by changes to the Sun integration’s next dawn and next dusk timestamp sensors, including area targets. Admins can change opening and closing triggers independently for matched single-area shade pairs. Existing weekday conditions and actions stay intact. Other sensor schedules remain informational; household permissions are unchanged.

One Home Assistant integration with 19 dashboard cards and household routine editing. Requires Home Assistant 2026.12.4 or newer. No separate card download or resource registration.

## Setup

1. Back up Home Assistant, dashboard resources and automations.yaml. Use standard UI-managed automations.yaml; custom YAML tags, aliases and anchors are not supported by the household editor.
2. In HACS → ⋮ → Custom repositories, add `https://github.com/lilwangang/one-stop-routines` as **Integration**. Download **One Stop Smart Homes**. Do not install the standalone dashboard plugin.
3. Restart Home Assistant when safe. In Settings → Devices & services → Add integration, select **One Stop Smart Homes**. Confirm household editing, then reload the browser.
4. Enable **Show routines clock** on Room Lights or Shade. An admin can create routines and select **Share with household** or **Stop sharing** on eligible schedules. Check with a regular account.

## Migrating from One Stop Cards

Keep dashboard configurations and standard card types. Before switching, record the old JavaScript resource URL. After adding this integration remove the old standalone One Stop Cards resource, then reload in a fresh browser tab. Verify the card picker and routine popup before uninstalling the standalone plugin. Do not remove unrelated personal resources. Private preview tags need a separate migration. To roll back, disable the integration, restore the prior plugin and resource, and reload. Never run two copies of the same card bundle.

## Access

All eligible household users can edit recognized One Stop routines, including those created before setup. They must be able to read the automation and control all targeted devices. Read-only users cannot edit. Creation, deletion and sharing remain admin-only. Members cannot retarget devices. Sharing exposes the schedule and its device actions to eligible members, not just the time. Review every target before sharing.

Other schedules are private by default. Only simple single-trigger schedules with supported direct actions qualify. No mixed branches, conditions, templates or indirect targets. If the share button is absent, keep that schedule admin-only. Changing a shared configuration outside the member editor can invalidate sharing; check again after admin edits.

Member saves update the selected block of automations.yaml locally and request a reload. Avoid simultaneous edits. If saving cannot be confirmed, check the saved schedule and active automation before retrying. Removing the integration removes the bundled cards and household editor, not the automations.
