import csk from "../assets/team-logos-optimized/csk.webp";
import mi from "../assets/team-logos-optimized/mi.webp";
import rcb from "../assets/team-logos-optimized/rcb.webp";
import kkr from "../assets/team-logos-optimized/kkr.webp";
import rr from "../assets/team-logos-optimized/rr.webp";
import dc from "../assets/team-logos-optimized/dc.webp";
import pbks from "../assets/team-logos-optimized/pbks.webp";
import srh from "../assets/team-logos-optimized/srh.webp";
import gt from "../assets/team-logos-optimized/gt.webp";
import lsg from "../assets/team-logos-optimized/lsg.webp";
import dcOld from "../assets/team-logos-optimized/dc_old.webp";
import gl from "../assets/team-logos-optimized/gl.webp";
import pwi from "../assets/team-logos-optimized/pwi.webp";
import rps from "../assets/team-logos-optimized/rps.webp";
import ktk from "../assets/team-logos-optimized/ktk.webp";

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
