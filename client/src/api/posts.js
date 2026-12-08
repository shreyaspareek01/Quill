import api from './axios';

export const getPosts = (params = {}) =>
  api.get('/posts/', { params });

export const searchPosts = (query, params = {}) =>
  api.get('/posts/search', { params: { q: query, ...params } });

export const getPost = (id) =>
  api.get(`/posts/${id}`);

export const createPost = (data) =>
  api.post('/posts/', data);

export const updatePost = (id, data) =>
  api.put(`/posts/${id}`, data);

export const deletePost = (id) =>
  api.delete(`/posts/${id}`);

export const getFollowingPosts = (params = {}) =>
  api.get('/posts/following', { params });

export const getUserPosts = (userId, params = {}) =>
  api.get(`/posts/user/${userId}`, { params });

export const getLikedPosts = (userId) =>
  api.get(`/posts/liked/${userId}`);

export const summarizePost = (id) =>
  api.post(`/posts/${id}/summarize`);

export const generateContent = (title) =>
  api.post('/posts/generate-content', { title });

export const generateCover = (title) =>
  api.post('/posts/generate-cover', { title });

export const polishTitle = (title) =>
  api.post('/posts/polish-title', { title });

export const getRecommendedPosts = (params = {}) =>
  api.get('/posts/recommended', { params });

export const getTrendingPosts = (params = {}) =>
  api.get('/posts/trending', { params });

export const sparkDiscussion = (id) =>
  api.post(`/posts/${id}/devil-comment`);

export const translatePost = (id, targetLanguage) =>
  api.post(`/posts/${id}/translate`, { target_language: targetLanguage });

