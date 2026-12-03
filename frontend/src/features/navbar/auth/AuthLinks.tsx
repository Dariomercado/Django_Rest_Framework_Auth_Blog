import { logout } from '@/redux/actions/auth/actions';
import { RootState } from '@/redux/reducers';
import { Menu, MenuButton, MenuItem, MenuItems } from '@headlessui/react';
import Image from 'next/image';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { useDispatch, useSelector } from 'react-redux';
import { UnknownAction } from 'redux';
import { ThunkDispatch } from 'redux-thunk';

export default function AuthLinks() {
  const profile = useSelector((state: RootState) => state.auth.profile);
  const user = useSelector((state: RootState) => state.auth.user);

  const dispatch: ThunkDispatch<any, any, UnknownAction> = useDispatch();
  const router = useRouter();
  const handleLogout = () => {
    dispatch(logout());
    router.push('/');
  };
  return (
    <div>
      <Menu as="div" className="relative inline-block text-left">
        <MenuButton>
          <Image
            className="h-10 w-auto"
            src={profile?.profile_picture?.url || '/assets/img/placeholder/media.jpg'}
            width={512}
            height={512}
            alt="profile-picture"
          />
        </MenuButton>

        <MenuItems
          transition
          className="absolute right-0 z-30 mt-2 w-56 origin-top-right divide-y divide-gray-100 dark:divide-dark-border dark:divide-dark-border rounded-md bg-white dark:bg-dark-second dark:bg-dark-second shadow-lg ring-1 ring-black/5 dark:ring-dark-border dark:ring-dark-border transition focus:outline-none data-[closed]:scale-95 data-[closed]:transform data-[closed]:opacity-0 data-[enter]:duration-100 data-[leave]:duration-75 data-[enter]:ease-out data-[leave]:ease-in"
        >
          <div className="px-4 py-3">
            <p className="text-sm">Signed in as:</p>
            <p className="truncate text-sm font-medium text-gray-900 dark:text-dark-txt dark:text-dark-txt">{user?.username}</p>
          </div>
          <MenuItem>
            <a
              href={`/@/${user?.username}`}
              className="block px-4 py-2 text-sm text-gray-700 dark:text-dark-txt-secondary dark:text-dark-txt-secondary data-[focus]:bg-gray-100 dark:data-[focus]:bg-dark-third dark:bg-dark-third dark:data-[focus]:bg-dark-third dark:bg-dark-third data-[focus]:text-gray-900 dark:data-[focus]:text-dark-txt dark:text-dark-txt dark:data-[focus]:text-dark-txt dark:text-dark-txt data-[focus]:outline-none"
            >
              Public Profile
            </a>
          </MenuItem>
          <MenuItem>
            <Link
              href="/profile"
              className="block px-4 py-2 text-sm text-gray-700 dark:text-dark-txt-secondary dark:text-dark-txt-secondary data-[focus]:bg-gray-100 dark:data-[focus]:bg-dark-third dark:bg-dark-third dark:data-[focus]:bg-dark-third dark:bg-dark-third data-[focus]:text-gray-900 dark:data-[focus]:text-dark-txt dark:text-dark-txt dark:data-[focus]:text-dark-txt dark:text-dark-txt data-[focus]:outline-none"
            >
              Account settings
            </Link>
          </MenuItem>
          <MenuItem>
            <button
              onClick={handleLogout}
              type="button"
              className="block w-full px-4 py-2 text-left text-sm text-gray-700 dark:text-dark-txt-secondary dark:text-dark-txt-secondary data-[focus]:bg-gray-100 dark:data-[focus]:bg-dark-third dark:bg-dark-third dark:data-[focus]:bg-dark-third dark:bg-dark-third data-[focus]:text-gray-900 dark:data-[focus]:text-dark-txt dark:text-dark-txt dark:data-[focus]:text-dark-txt dark:text-dark-txt data-[focus]:outline-none"
            >
              Sign out
            </button>
          </MenuItem>
        </MenuItems>
      </Menu>
    </div>
  );
}
