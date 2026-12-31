import React, { createContext, useContext, useState, useEffect } from 'react';
import { 
  onIdTokenChanged, 
  signInWithEmailAndPassword, 
  createUserWithEmailAndPassword, 
  signOut as firebaseSignOut,
  updateProfile 
} from 'firebase/auth';
import { auth } from '../firebase';

const AuthContext = createContext({
  currentUser: null,
  loading: true,
  signup: async () => {},
  login: async () => {},
  logout: async () => {},
  getFreshIdToken: async () => null
});

const syncAuthStorage = (uid, token) => {
  if (typeof chrome === 'undefined' || !chrome?.storage?.local) return;
  if (uid) {
    chrome.storage.local.set({
      nc_current_uid: uid,
      ...(token ? { nc_id_token: token } : {}),
    });
  } else {
    chrome.storage.local.remove(['nc_current_uid', 'nc_id_token']);
  }
};

export const AuthProvider = ({ children }) => {
  const [currentUser, setCurrentUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // onIdTokenChanged fires on sign-in, sign-out, AND automatic hourly token refreshes
    const unsubscribe = onIdTokenChanged(auth, async (user) => {
      setCurrentUser(user);
      if (user) {
        try {
          const token = await user.getIdToken();
          syncAuthStorage(user.uid, token);
        } catch (err) {
          console.warn('[AuthContext] Failed to refresh Firebase ID token:', err?.message || err);
          syncAuthStorage(user.uid, null);
        }
      } else {
        syncAuthStorage(null, null);
      }
      setLoading(false);
    });

    return () => unsubscribe();
  }, []);

  /**
   * Returns a valid, refreshed Firebase ID token. Safely returns null on failure.
   */
  const getFreshIdToken = async (forceRefresh = false) => {
    const user = auth?.currentUser;
    if (!user) return null;
    try {
      const token = await user.getIdToken(forceRefresh);
      syncAuthStorage(user.uid, token);
      return token;
    } catch (err) {
      console.warn('[AuthContext] Token refresh error:', err?.message || err);
      return null;
    }
  };

  /**
   * Creates a new Firebase Auth account with email, password, and updates display name.
   */
  const signup = async (email, password, name) => {
    const userCredential = await createUserWithEmailAndPassword(auth, email, password);
    if (name && userCredential.user) {
      await updateProfile(userCredential.user, { displayName: name });
      // Update local state with updated user profile
      setCurrentUser({
        ...userCredential.user,
        displayName: name
      });
    }
    return userCredential;
  };

  /**
   * Logs in an existing user using email and password.
   */
  const login = (email, password) => {
    return signInWithEmailAndPassword(auth, email, password);
  };

  /**
   * Logs out the current user.
   */
  const logout = () => {
    return firebaseSignOut(auth);
  };

  const value = {
    currentUser,
    loading,
    signup,
    login,
    logout,
    getFreshIdToken
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
