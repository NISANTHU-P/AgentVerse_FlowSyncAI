import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { User, Lock, Trash2 } from 'lucide-react'
import { useAuth } from '@/context/AuthContext'
import { userApi } from '@/api/auth'
import { Input } from '@/components/common/FormFields'
import { Button } from '@/components/common/Button'
import { Modal } from '@/components/common/Modal'
import { formatDate, getErrorMessage } from '@/utils'

const profileSchema = z.object({
  full_name: z.string().min(2, 'At least 2 characters').max(150).optional().or(z.literal('')),
  timezone: z.string().max(60).optional().or(z.literal('')),
})
const passwordSchema = z.object({
  current_password: z.string().min(1, 'Required'),
  new_password: z.string()
    .min(8, 'At least 8 characters')
    .regex(/[A-Z]/, 'Needs uppercase')
    .regex(/[a-z]/, 'Needs lowercase')
    .regex(/[0-9]/, 'Needs digit')
    .regex(/[^A-Za-z0-9]/, 'Needs special char'),
  confirm_password: z.string(),
}).refine((d) => d.new_password === d.confirm_password, {
  message: 'Passwords do not match',
  path: ['confirm_password'],
})

type ProfileForm = z.infer<typeof profileSchema>
type PasswordForm = z.infer<typeof passwordSchema>

export default function ProfilePage() {
  const { user, setUser, logout } = useAuth()
  const [showDeactivate, setShowDeactivate] = useState(false)
  const qc = useQueryClient()

  const profileForm = useForm<ProfileForm>({
    resolver: zodResolver(profileSchema),
    defaultValues: { full_name: user?.full_name ?? '', timezone: user?.timezone ?? '' },
  })
  const passwordForm = useForm<PasswordForm>({ resolver: zodResolver(passwordSchema) })

  const updateProfile = useMutation({
    mutationFn: (data: ProfileForm) =>
      userApi.updateMe({
        full_name: data.full_name || undefined,
        timezone: data.timezone || undefined,
      }),
    onSuccess: (updated) => {
      setUser(updated)
      toast.success('Profile updated!')
    },
    onError: (err) => toast.error(getErrorMessage(err)),
  })

  const changePassword = useMutation({
    mutationFn: (data: PasswordForm) => userApi.changePassword(data),
    onSuccess: () => {
      toast.success('Password changed!')
      passwordForm.reset()
    },
    onError: (err) => toast.error(getErrorMessage(err)),
  })

  const deactivate = useMutation({
    mutationFn: () => userApi.deactivateAccount(),
    onSuccess: () => logout(),
    onError: (err) => toast.error(getErrorMessage(err)),
  })

  if (!user) return null

  return (
    <div className="space-y-6 max-w-2xl">
      <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Profile</h1>

      {/* Account info */}
      <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5">
        <div className="flex items-center gap-4 mb-5">
          <div className="h-16 w-16 rounded-full bg-blue-600 flex items-center justify-center flex-shrink-0">
            <span className="text-2xl font-bold text-white">{user.full_name.charAt(0).toUpperCase()}</span>
          </div>
          <div>
            <p className="font-semibold text-gray-900 dark:text-gray-100">{user.full_name}</p>
            <p className="text-sm text-gray-500 dark:text-gray-400">{user.email}</p>
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
              Member since {formatDate(user.created_at)}
            </p>
          </div>
        </div>

        <form onSubmit={profileForm.handleSubmit((d) => updateProfile.mutate(d))} className="space-y-4">
          <Input
            label="Full Name"
            error={profileForm.formState.errors.full_name?.message}
            {...profileForm.register('full_name')}
          />
          <Input
            label="Timezone"
            placeholder="e.g. America/New_York"
            error={profileForm.formState.errors.timezone?.message}
            {...profileForm.register('timezone')}
          />
          <div className="flex justify-end">
            <Button type="submit" isLoading={updateProfile.isPending}>
              <User className="h-4 w-4" /> Save Profile
            </Button>
          </div>
        </form>
      </div>

      {/* Change password */}
      <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5">
        <h2 className="font-semibold text-gray-900 dark:text-gray-100 mb-4">Change Password</h2>
        <form onSubmit={passwordForm.handleSubmit((d) => changePassword.mutate(d))} className="space-y-4">
          <Input
            label="Current Password"
            type="password"
            autoComplete="current-password"
            error={passwordForm.formState.errors.current_password?.message}
            {...passwordForm.register('current_password')}
          />
          <Input
            label="New Password"
            type="password"
            autoComplete="new-password"
            error={passwordForm.formState.errors.new_password?.message}
            {...passwordForm.register('new_password')}
          />
          <Input
            label="Confirm New Password"
            type="password"
            autoComplete="new-password"
            error={passwordForm.formState.errors.confirm_password?.message}
            {...passwordForm.register('confirm_password')}
          />
          <div className="flex justify-end">
            <Button type="submit" isLoading={changePassword.isPending}>
              <Lock className="h-4 w-4" /> Change Password
            </Button>
          </div>
        </form>
      </div>

      {/* Danger zone */}
      <div className="bg-white dark:bg-gray-900 rounded-xl border border-red-200 dark:border-red-900 p-5">
        <h2 className="font-semibold text-red-600 dark:text-red-400 mb-2">Danger Zone</h2>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Deactivating your account is irreversible. All data is preserved but you will not be able to log in.
        </p>
        <Button variant="danger" onClick={() => setShowDeactivate(true)}>
          <Trash2 className="h-4 w-4" /> Deactivate Account
        </Button>
      </div>

      <Modal isOpen={showDeactivate} onClose={() => setShowDeactivate(false)} title="Deactivate Account">
        <p className="text-sm text-gray-600 dark:text-gray-400 mb-6">
          Are you sure you want to deactivate your account? You will be logged out immediately.
        </p>
        <div className="flex justify-end gap-3">
          <Button variant="outline" onClick={() => setShowDeactivate(false)}>Cancel</Button>
          <Button variant="danger" isLoading={deactivate.isPending} onClick={() => deactivate.mutate()}>
            Deactivate
          </Button>
        </div>
      </Modal>
    </div>
  )
}
