import { apiFetch } from './client'
import type { User } from '../types'

interface TokenPair {
  access_token: string
  refresh_token: string
}

export function register(email: string, password: string, name: string): Promise<User> {
  return apiFetch<User>('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ email, password, name }),
  })
}

export function login(email: string, password: string): Promise<TokenPair> {
  return apiFetch<TokenPair>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  })
}

export function fetchMe(): Promise<User> {
  return apiFetch<User>('/users/me')
}
