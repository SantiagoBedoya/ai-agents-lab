export interface Profile {
  displayName?: string;
}

export function getDisplayName(profile?: Profile): string {
  return profile.displayName ?? "Anonymous";
}
