import csk from "../assets/team-logos/csk.png";
import mi from "../assets/team-logos/mi.png";
import rcb from "../assets/team-logos/rcb.png";
import kkr from "../assets/team-logos/kkr.png";
import rr from "../assets/team-logos/rr.png";
import dc from "../assets/team-logos/dc.png";
import pbks from "../assets/team-logos/pbks.png";
import srh from "../assets/team-logos/srh.png";
import gt from "../assets/team-logos/gt.png";
import lsg from "../assets/team-logos/lsg.png";
import dcOld from "../assets/team-logos/dc_old.png";
import gl from "../assets/team-logos/gl.png";
import pwi from "../assets/team-logos/pwi.png";
import rps from "../assets/team-logos/rps.png";
import ktk from "../assets/team-logos/ktk.png";

const TEAM_LOGOS = {
  "Chennai Super Kings": csk,
  "Mumbai Indians": mi,
  "Royal Challengers Bengaluru": rcb,
  "Royal Challengers Bangalore": rcb,
  "Kolkata Knight Riders": kkr,
  "Rajasthan Royals": rr,
  "Delhi Capitals": dc,
  "Delhi Daredevils": dc,
  "Punjab Kings": pbks,
  "Kings XI Punjab": pbks,
  "Sunrisers Hyderabad": srh,
  "Gujarat Titans": gt,
  "Lucknow Super Giants": lsg,
  "Deccan Chargers": dcOld,
  "Gujarat Lions": gl,
  "Pune Warriors": pwi,
  "Pune Warriors India": pwi,
  "Rising Pune Supergiant": rps,
  "Rising Pune Supergiants": rps,
  "Kochi Tuskers Kerala": ktk,
};

export function getTeamLogo(teamName) {
  if (typeof teamName !== "string" || teamName.trim() === "") {
    return null;
  }
  return TEAM_LOGOS[teamName] ?? null;
}

export default TEAM_LOGOS;