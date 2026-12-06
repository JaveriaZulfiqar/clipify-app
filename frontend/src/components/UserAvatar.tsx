import { useEffect, useState } from "react";
import { apiFetchBlob } from "@/lib/apiClient";

interface AvatarUser {
  name?: string | null;
  picture?: string | null;
  avatar_url?: string | null;
  avatar_color?: string | null;
}

export function UserAvatar({ user, size = 32, className = "" }: { user: AvatarUser | null; size?: number; className?: string }) {
  const [uploadedUrl, setUploadedUrl] = useState("");

  useEffect(() => {
    if (!user?.avatar_url) { setUploadedUrl(""); return; }
    let cancelled = false;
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
