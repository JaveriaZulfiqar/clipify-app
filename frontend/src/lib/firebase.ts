import { initializeApp } from "firebase/app";
import { getFirestore, collection, addDoc, getDocs, query, where, orderBy, doc, setDoc, getDoc } from "firebase/firestore";
import { getAuth } from "firebase/auth";

const firebaseConfig = {
  apiKey:            import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain:        import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId:         import.meta.env.VITE_FIREBASE_PROJECT_ID,
  storageBucket:     import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  appId:             import.meta.env.VITE_FIREBASE_APP_ID,
};

const app = initializeApp(firebaseConfig);
export const db = getFirestore(app);
export const auth = getAuth(app);

// USER PROFILE
export async function saveUserProfile(user: { uid: string; name: string; email: string; picture: string }) {
  await setDoc(doc(db, "users", user.uid), {
    ...user,
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  }, { merge: true });
}

export async function getUserProfile(uid: string) {
  const snap = await getDoc(doc(db, "users", uid));
  return snap.exists() ? snap.data() : null;
}

// SAVE SCRIPT TO HISTORY
export async function saveScriptToHistory(uid: string, data: {
  topic: string;
  script: string;
  hooks: string[];
  style: string;
  platform: string;
  word_count: number;
}) {
  await addDoc(collection(db, "scripts"), {
    uid,
    ...data,
    createdAt: new Date().toISOString(),
  });
}

// GET SCRIPT HISTORY
export async function getScriptHistory(uid: string) {
  const q = query(
    collection(db, "scripts"),
    where("uid", "==", uid),
    orderBy("createdAt", "desc")
  );
  const snap = await getDocs(q);
  return snap.docs.map(d => ({ id: d.id, ...d.data() }));
}

// SAVE VOICE TO HISTORY
export async function saveVoiceToHistory(uid: string, data: {
  script: string;
  tone: string;
  gender: string;
  speed: string;
  pitch: string;
  format: string;
}) {
  await addDoc(collection(db, "voiceovers"), {
    uid,
    ...data,
    createdAt: new Date().toISOString(),
  });
}

// GET VOICE HISTORY
export async function getVoiceHistory(uid: string) {
  const q = query(
    collection(db, "voiceovers"),
    where("uid", "==", uid),
    orderBy("createdAt", "desc")
  );
  const snap = await getDocs(q);
  return snap.docs.map(d => ({ id: d.id, ...d.data() }));
}

// SAVE USER PREFERENCES
export async function saveUserPreferences(uid: string, prefs: {
  language?: string;
  defaultStyle?: string;
  defaultVoice?: string;
}) {
  await setDoc(doc(db, "preferences", uid), {
    ...prefs,
    updatedAt: new Date().toISOString(),
  }, { merge: true });
}

// GET USER PREFERENCES
export async function getUserPreferences(uid: string) {
  const snap = await getDoc(doc(db, "preferences", uid));
  return snap.exists() ? snap.data() : null;
}
