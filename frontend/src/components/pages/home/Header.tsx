import Image from 'next/image';

export default function Header() {
  return (
    <div className="relative">
      <div className="mx-auto max-w-7xl">
        <div className="relative z-10 lg:w-full lg:max-w-2xl">
          <svg
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            aria-hidden="true"
            className="absolute inset-y-0 right-8 hidden h-full w-80 translate-x-1/2 transform fill-white dark:fill-dark-main lg:block"
          >
            <polygon points="0,0 90,0 50,100 0,100" />
          </svg>

          <div className="relative px-6 py-32 sm:py-40 lg:px-8 lg:py-56 lg:pr-0">
            <div className="mx-auto max-w-2xl lg:mx-0 lg:max-w-xl">
              <div className="hidden sm:mb-10 sm:flex">
                <div className="relative rounded-full px-3 py-1 text-sm/6 text-gray-500 ring-1 ring-gray-900/10 hover:ring-gray-900/20 dark:text-dark-txt-secondary dark:ring-white/15 dark:hover:ring-white/30">
                  Backend, data and security
                </div>
              </div>
              <h1 className="text-pretty text-5xl font-semibold tracking-tight text-gray-900 dark:text-white sm:text-7xl">
                A blog about building software
              </h1>
              <p className="mt-8 text-pretty text-lg font-medium text-gray-500 dark:text-dark-txt-secondary sm:text-xl/8">
                Notes on Django, APIs, databases and the systems around them: what worked,
                what broke, and the reasons behind both.
              </p>
            </div>
          </div>
        </div>
      </div>
      <div className="bg-gray-50 dark:bg-dark-main lg:absolute lg:inset-y-0 lg:right-0 lg:w-1/2">
        <Image
          width={1280}
          height={720}
          alt=""
          src="https://images.unsplash.com/photo-1483389127117-b6a2102724ae?ixlib=rb-4.0.3&ixid=MnwxMjA3fDB8MHxwaG90by1wYWdlfHx8fGVufDB8fHx8&auto=format&fit=crop&w=1587&q=80"
          className="aspect-[3/2] object-cover lg:aspect-auto lg:size-full"
        />
      </div>
    </div>
  );
}
