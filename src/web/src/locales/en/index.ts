import { enCommon } from './common';
import { enChart } from './chart';
import { enNav } from './nav';
import { enDash } from './dash';
import { enAdmin } from './admin';
import { enDocs } from './docs';
import { enUser } from './user';
import { enCockpit } from './cockpit';

export const enUS = {
  ...enCommon,
  chart: enChart,
  nav: enNav,
  dash: enDash,
  admin: enAdmin,
  docs: enDocs,
  user: enUser,
  cockpit: enCockpit,
};
