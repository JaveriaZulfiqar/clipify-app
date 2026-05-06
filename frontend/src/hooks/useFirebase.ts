import { useEffect } from "react";
import { useAuth } from "@/context/AuthContext";
import { saveUserProfile } from "@/lib/firebase";

export function useFirebaseSync() {
  const { user } = useAuth();

  useEffect(() => {
    if (user) {
      saveUserProfile({
        uid: btoa(user.email),
        name: user.name,
        email: user.email,
        picture: user.picture,
      }).catch(console.error);
    }
  }, [user]);
}
