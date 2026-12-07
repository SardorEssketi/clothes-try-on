import { createCn } from 'cn/config'

/**
 * Class merging (clsx + tailwind-merge rules). The kiosk's own type scale from theme.css is
 * registered as font sizes; otherwise `text-lead` would be read as a colour and dropped
 * when a `text-<colour>` class follows it.
 */
export const cn = createCn({
  extend: { classGroups: { 'font-size': [{ text: ['caption', 'body', 'lead', 'title', 'display'] }] } },
})
