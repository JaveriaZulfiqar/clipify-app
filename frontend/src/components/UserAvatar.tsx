import { useEffect, useState } from "react";
import { apiFetchBlob } from "@/lib/apiClient";

interface AvatarUser {
  name?: string | null;
  picture?: string | null;
  avatar_url?: string | null;
  avatar_color?: string | null;
}

// Shared avatar rendering — sidebar and Settings both need the same
// resolution order: a custom-uploaded photo, then a chosen color swatch,
// then the Google account picture, then a plain initial. Kept in one place
// so a change to any of those (e.g. a new fallback) doesn't need updating
// in two components that would otherwise quietly drift apart.
export function UserAvatar({ user, size = 32, className = "" }: { user: AvatarUser | null; size?: number; className?: string }) {
  const [uploadedUrl, setUploadedUrl] = useState("");

  useEffect(() => {
    if (!user?.avatar_url) { setUploadedUrl(""); return; }
    let cancelled = false;
    // Fetched through the authenticated backend route, not the raw
    // storage_url directly — MinIO/S3 isn't reachable from the browser on
    // a real deploy, same reasoning as the video/thumbnail preview fetches.
    apiFetchBlob("/auth/me/avatar/image")
      .then((blob) => { if (!cancelled) setUploadedUrl(URL.createObjectURL(blob)); })
      .catch(() => { if (!cancelled) setUploadedUrl(""); });
    return () => { cancelled = true; };
  }, [user?.avatar_url]);

  const style = { height: size, width: size, fontSize: size * 0.42 };
  const initial = user?.name?.trim()?.charAt(0)?.toUpperCase() || "?";

  if (user?.avatar_url && uploadedUrl) {
    return <img src={uploadedUrl} alt={user.name ?? "Avatar"} style={style} className={`rounded-full object-cover ${className}`} />;
  }
  if (user?.avatar_color) {
    return (
      <div style={{ ...style, backgroundColor: user.avatar_color }} className={`flex items-center justify-center rounded-full font-semibold text-white ${className}`}>
        {initial}
      </div>
    );
  }
  if (user?.picture) {
    return <img src={user.picture} alt={user.name ?? "Avatar"} style={style} className={`rounded-full object-cover ${className}`} />;
  }
  return (
    <div style={style} className={`flex items-center justify-center rounded-full bg-primary/20 font-semibold text-primary ${className}`}>
      {initial}
    </div>
  );
}
